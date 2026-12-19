import json
from pathlib import Path

from src.approval import audit_logger


def test_audit_logger_writes_to_repository_results_locally(monkeypatch, tmp_path):
    root = tmp_path / "repo"
    monkeypatch.setattr(audit_logger, "ROOT", root)
    monkeypatch.delenv("VERCEL", raising=False)

    logger = audit_logger.AuditLogger()
    record = logger.log("action-1", "created")

    assert logger.output_dir == root / "results" / "approval"
    assert json.loads(logger.log_path.read_text(encoding="utf-8")) == record


def test_audit_logger_uses_writable_temp_directory_on_vercel(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(audit_logger, "gettempdir", lambda: str(tmp_path))

    logger = audit_logger.AuditLogger()
    record = logger.log("action-1", "created")
    saved_path = logger.save()

    assert logger.output_dir == tmp_path / "zergro" / "approval"
    assert json.loads(logger.log_path.read_text(encoding="utf-8")) == record
    assert json.loads(Path(saved_path).read_text(encoding="utf-8")) == [record]
