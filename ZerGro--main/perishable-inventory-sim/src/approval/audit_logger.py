
import json
import copy
import os
from pathlib import Path
from datetime import datetime, timezone
from tempfile import gettempdir
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]


class AuditLogger:

    def __init__(self):

        if os.getenv("VERCEL"):
            self.output_dir = Path(gettempdir()) / "zergro" / "approval"
        else:
            self.output_dir = ROOT / "results" / "approval"

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        self.session_id = uuid4().hex

        self.log_path = (
            self.output_dir /
            f"audit_{self.session_id}.jsonl"
        )

        self.logs = []

        print("Audit Logger initialized successfully.")


    def log(
        self,
        action_id,
        event,
        planner="System",
        details=None
    ):

        record = {
            "event_id": uuid4().hex,
            "session_id": self.session_id,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "action_id": action_id,
            "event": event,
            "planner": planner,
            "details": copy.deepcopy(details or {})
        }

        with open(
            self.log_path,
            "a",
            encoding="utf-8"
        ) as file:

            file.write(
                json.dumps(record, default=str) + "\n"
            )

        self.logs.append(record)

        return copy.deepcopy(record)


    def get_history(self, action_id=None):

        if action_id is None:
            return copy.deepcopy(self.logs)

        return copy.deepcopy([
            record
            for record in self.logs
            if record["action_id"] == action_id
        ])


    def save(self):

        output_path = (
            self.output_dir /
            f"approval_audit_{self.session_id}.json"
        )

        with open(
            output_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                self.logs,
                file,
                indent=4,
                default=str
            )

        return str(output_path)
