#!/usr/bin/env python3
"""Static contract check for release image workflows.

Ensures both release paths build local candidates without pushing, run the
Trivy gate for both images before any publication, always upload the full
Trivy reports, and publish only through the identity-preserving helper.
"""
from pathlib import Path

WORKFLOWS = (
    ("publish-release.yml", "RELEASE_TAG: ${{ github.ref_name }}"),
    ("release-images.yml", "RELEASE_TAG: ${{ github.event.release.tag_name }}"),
)

for filename, release_tag_expr in WORKFLOWS:
    path = Path(".github/workflows") / filename
    text = path.read_text()
    assert "aquasecurity/setup-trivy@v0.3.1" in text, filename
    assert "version: v0.77.0" in text, filename
    assert "push: true" not in text, f"{filename}: images must not be pushed before scanning"
    assert "docker push" not in text, f"{filename}: publication must use the checked helper"
    assert text.count("push: false") >= 2, f"{filename}: both candidate builds need push: false"
    assert text.count("load: true") >= 2, f"{filename}: both candidate builds need load: true"
    assert "tags: mcms-release-app:candidate" in text, filename
    assert "tags: mcms-release-web:candidate" in text, filename

    steps = [
        ("app candidate build", text.index("file: docker/app/Dockerfile")),
        ("web candidate build", text.index("file: docker/nginx/Dockerfile")),
        ("Trivy gate", text.index(".github/scripts/release-images.py gate")),
        ("artifact upload", text.index("actions/upload-artifact@v4")),
        ("registry login", text.index("docker/login-action@v3")),
        ("checked publish", text.index(".github/scripts/release-images.py publish")),
        ("ready marker", text.index("mcms-images-ready.json")),
    ]
    for (left_name, left), (right_name, right) in zip(steps, steps[1:]):
        assert left < right, f"{filename}: {left_name} must precede {right_name}"

    gate_start = steps[2][1]
    upload_start = steps[3][1]
    login_start = steps[4][1]
    publish_start = steps[5][1]
    always_pos = text.index("if: always()")
    gate_block = text[gate_start:upload_start]
    assert "--report-dir trivy-reports" in gate_block, filename
    assert "--metadata release-images.json" in gate_block, filename
    assert "--app-ref mcms-release-app:candidate" in gate_block, filename
    assert "--web-ref mcms-release-web:candidate" in gate_block, filename
    assert gate_start < always_pos < upload_start, filename
    assert text.count("if: always()") == 1, filename
    assert "trivy-reports/*.json" in text[upload_start:login_start], filename
    assert '--release-tag "$RELEASE_TAG"' in text[publish_start:], filename
    assert "--app-repo ghcr.io/mirivlad/mcms-app" in text[publish_start:], filename
    assert "--web-repo ghcr.io/mirivlad/mcms-web" in text[publish_start:], filename
    assert release_tag_expr in text[login_start:], filename

print("Release workflow security gate contract OK")
