#!/usr/bin/env python3
"""Gate release candidate images before publishing and publish exact scanned IDs.

Both release workflows build app and web images locally (load: true) and invoke
`gate` before any release tag is pushed.  `gate` records the candidate image
IDs, writes full Trivy JSON reports (without --ignore-unfixed), and fails if
either image has fixable CRITICAL/HIGH findings or if Trivy fails to scan.
`publish` verifies the recorded gate result and image IDs, then tags and pushes
those exact local image IDs to version/stable/latest.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

DOCKER = os.environ.get("DOCKER_BIN", "docker")
TRIVY = os.environ.get("TRIVY_BIN", "trivy")
IMAGE_NAMES = ("app", "web")
FIXABLE_SEVERITIES = ("CRITICAL", "HIGH")
IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
RELEASE_TAG_RE = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+$")


def run(command, check=True):
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stdout or ''}"
        )
    return result


def image_id(ref):
    value = run([DOCKER, "image", "inspect", "--format", "{{.Id}}", ref]).stdout.strip()
    if not IMAGE_ID_RE.fullmatch(value):
        raise RuntimeError(f"{ref}: unexpected docker image id {value!r}")
    return value


def write_json(path, payload):
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def summarize_report(report_path, expected_image=None):
    data = json.loads(pathlib.Path(report_path).read_text())
    if not isinstance(data, dict) or "SchemaVersion" not in data or "ArtifactName" not in data:
        raise RuntimeError(f"{report_path}: not a Trivy JSON report")
    if expected_image is not None and data.get("ArtifactName") != expected_image:
        raise RuntimeError(
            f"{report_path}: report target {data.get('ArtifactName')!r} "
            f"differs from expected image {expected_image!r}"
        )
    all_counts = {}
    fixable = {severity: [] for severity in FIXABLE_SEVERITIES}
    for result in data.get("Results", []):
        target = result.get("Target", "")
        for vuln in result.get("Vulnerabilities") or []:
            severity = vuln.get("Severity", "UNKNOWN")
            all_counts[severity] = all_counts.get(severity, 0) + 1
            if severity in fixable and vuln.get("FixedVersion"):
                fixable[severity].append(
                    {
                        "cve": vuln.get("VulnerabilityID"),
                        "package": vuln.get("PkgName"),
                        "installed": vuln.get("InstalledVersion"),
                        "fixed": vuln.get("FixedVersion"),
                        "target": target,
                    }
                )
    return {
        "all_severities": all_counts,
        "fixable_critical": len(fixable["CRITICAL"]),
        "fixable_high": len(fixable["HIGH"]),
        "fixable_findings": fixable["CRITICAL"] + fixable["HIGH"],
    }


def cmd_gate(args):
    report_dir = pathlib.Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    refs = {"app": args.app_ref, "web": args.web_ref}
    metadata = {"gate_passed": False, "images": {}}
    scanner_failed = False
    gate_failed = False

    for name in IMAGE_NAMES:
        ref = refs[name]
        report_path = report_dir / f"mcms-{name}-full.json"
        entry = {
            "ref": ref,
            "id": None,
            "report": str(report_path),
            "gate_passed": False,
        }
        metadata["images"][name] = entry
        try:
            ident = image_id(ref)
            entry["id"] = ident
            report_path.unlink(missing_ok=True)
            result = run(
                [
                    TRIVY,
                    "image",
                    "--quiet",
                    "--scanners",
                    "vuln",
                    "--format",
                    "json",
                    "--output",
                    str(report_path),
                    ident,
                ],
                check=False,
            )
            if result.returncode != 0:
                raise RuntimeError(f"Trivy exited {result.returncode}:\n{result.stdout or ''}")
            if not report_path.is_file():
                raise RuntimeError("Trivy did not create the full report")
            summary = summarize_report(report_path, expected_image=ident)
            entry.update(summary)
            entry["gate_passed"] = (
                summary["fixable_critical"] == 0 and summary["fixable_high"] == 0
            )
            print(
                f"{name}: image {ref} ({ident}); report {report_path}; "
                f"all={summary['all_severities']}; "
                f"fixable CRITICAL={entry['fixable_critical']} "
                f"HIGH={entry['fixable_high']}",
                flush=True,
            )
            if not entry["gate_passed"]:
                gate_failed = True
                for finding in summary["fixable_findings"]:
                    print(
                        f"  BLOCKED {finding['cve']} {finding['package']} "
                        f"{finding['installed']} -> {finding['fixed']} "
                        f"({finding['target']})",
                        flush=True,
                    )
        except Exception as exc:  # fail closed on any scanner/report error
            scanner_failed = True
            entry["scanner_error"] = str(exc)
            print(f"ERROR: {name} scan failed for {ref}: {exc}", file=sys.stderr, flush=True)

    gate_passed = (
        not gate_failed
        and not scanner_failed
        and all(metadata["images"][name].get("gate_passed") for name in IMAGE_NAMES)
    )
    metadata["gate_passed"] = gate_passed
    write_json(args.metadata, metadata)
    write_json(report_dir / "gate-summary.json", metadata)
    print(f"Release image gate: {'PASSED' if gate_passed else 'FAILED'}", flush=True)
    return 0 if gate_passed else 1


def parse_push_digest(output):
    matches = re.findall(r"digest:\s*(sha256:[0-9a-f]{64})", output)
    if not matches:
        raise RuntimeError(f"docker push output did not report a manifest digest:\n{output}")
    return matches[-1]


def cmd_publish(args):
    metadata_path = pathlib.Path(args.metadata)
    metadata = json.loads(metadata_path.read_text())
    if metadata.get("gate_passed") is not True:
        raise RuntimeError("release image gate did not pass; refusing to publish")
    if not RELEASE_TAG_RE.fullmatch(args.release_tag):
        raise RuntimeError(f"invalid release tag: {args.release_tag!r}")
    images = metadata.get("images", {})
    if set(images) != set(IMAGE_NAMES):
        raise RuntimeError(f"metadata image set mismatch: {sorted(images)}")
    repos = {"app": args.app_repo, "web": args.web_repo}
    preflight = {}

    # Verify both scanned images still exist with the exact recorded IDs before
    # publishing any tag for either image.
    for name in IMAGE_NAMES:
        info = images[name]
        if (
            info.get("gate_passed") is not True
            or info.get("fixable_critical") != 0
            or info.get("fixable_high") != 0
            or info.get("scanner_error")
        ):
            raise RuntimeError(f"{name}: gate metadata is not clean")
        report = pathlib.Path(info.get("report", ""))
        if not report.is_file():
            raise RuntimeError(f"{name}: missing Trivy report {report}")
        recorded_id = info.get("id")
        if not isinstance(recorded_id, str) or not IMAGE_ID_RE.fullmatch(recorded_id):
            raise RuntimeError(f"{name}: invalid recorded image id {recorded_id!r}")
        report_summary = summarize_report(report, expected_image=recorded_id)
        if report_summary["fixable_critical"] or report_summary["fixable_high"]:
            raise RuntimeError(f"{name}: report contains fixable CRITICAL/HIGH findings")
        current_id = image_id(info["ref"])
        if current_id != recorded_id:
            raise RuntimeError(
                f"{name}: candidate {info['ref']} changed after scan: "
                f"scanned {recorded_id}, current {current_id}"
            )
        if image_id(recorded_id) != recorded_id:
            raise RuntimeError(f"{name}: scanned image id {recorded_id} is no longer available")
        preflight[name] = {
            "id": recorded_id,
            "ref": info["ref"],
            "repo": repos[name],
        }

    published = {
        name: {
            "id": preflight[name]["id"],
            "ref": preflight[name]["ref"],
            "repo": preflight[name]["repo"],
            "digest": None,
            "tags": {},
        }
        for name in IMAGE_NAMES
    }
    # Publish version tags for both images first, then stable/latest.  No push
    # happens unless both images passed the gate and identity preflight.
    for tag in (args.release_tag, "stable", "latest"):
        for name in IMAGE_NAMES:
            info = preflight[name]
            image_ref = f"{info['repo']}:{tag}"
            run([DOCKER, "tag", info["id"], image_ref])
            if image_id(image_ref) != info["id"]:
                raise RuntimeError(f"{image_ref}: tag does not point to scanned image {info['id']}")
            result = run([DOCKER, "push", image_ref], check=False)
            print(result.stdout, end="", flush=True)
            if result.returncode != 0:
                raise RuntimeError(f"docker push failed ({result.returncode}) for {image_ref}")
            digest = parse_push_digest(result.stdout)
            previous = published[name]["digest"]
            if previous is not None and previous != digest:
                raise RuntimeError(
                    f"{image_ref}: published digest {digest} differs from {previous}"
                )
            if image_id(image_ref) != info["id"]:
                raise RuntimeError(f"{image_ref}: local tag changed during publish")
            published[name]["digest"] = digest
            published[name]["tags"][tag] = digest
            print(
                f"Published {image_ref} from scanned image {info['id']} "
                f"manifest {digest}",
                flush=True,
            )

    out_path = (
        pathlib.Path(args.published_metadata)
        if args.published_metadata
        else metadata_path.with_name("release-images-published.json")
    )
    write_json(
        out_path,
        {"release_tag": args.release_tag, "images": published},
    )
    print(f"Published tags for {args.release_tag} from scanned image IDs; metadata {out_path}", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    gate = subparsers.add_parser("gate", help="scan candidates and enforce fixable C/H gate")
    gate.add_argument("--report-dir", required=True)
    gate.add_argument("--metadata", required=True)
    gate.add_argument("--app-ref", required=True)
    gate.add_argument("--web-ref", required=True)
    gate.set_defaults(func=cmd_gate)

    publish = subparsers.add_parser("publish", help="publish exact scanned image IDs")
    publish.add_argument("--metadata", required=True)
    publish.add_argument("--release-tag", required=True)
    publish.add_argument("--app-repo", required=True)
    publish.add_argument("--web-repo", required=True)
    publish.add_argument("--published-metadata")
    publish.set_defaults(func=cmd_publish)

    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # fail closed with a readable message
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
