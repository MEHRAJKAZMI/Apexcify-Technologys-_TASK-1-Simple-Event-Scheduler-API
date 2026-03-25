from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from threading import Lock
from typing import Optional

from flask import Flask, jsonify, request, send_from_directory

DATE_FORMAT = "%Y-%m-%d"
SUPPORTED_EVENT_FIELDS = {"title", "date", "description"}


def parse_date(value: str) -> Optional[date]:
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None


def sort_events(events: list[dict]) -> list[dict]:
    return sorted(events, key=lambda item: (item["date"], item["id"]))


def validate_event_payload(payload: object, *, partial: bool = False) -> tuple[list[str], dict]:
    if not isinstance(payload, dict):
        return ["Request body must be a JSON object"], {}

    errors: list[str] = []
    cleaned: dict[str, str] = {}

    unsupported_fields = sorted(set(payload) - SUPPORTED_EVENT_FIELDS)
    if unsupported_fields:
        errors.append(f"Unsupported fields: {', '.join(unsupported_fields)}")

    if partial and not any(field in payload for field in SUPPORTED_EVENT_FIELDS):
        errors.append("At least one supported field must be provided")

    if not partial or "title" in payload:
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append("title is required and must be a non-empty string")
        else:
            cleaned["title"] = title.strip()

    if not partial or "date" in payload:
        raw_date = payload.get("date")
        if not isinstance(raw_date, str):
            errors.append("date is required and must be a string in YYYY-MM-DD format")
        else:
            parsed_date = parse_date(raw_date)
            if not parsed_date:
                errors.append("date must be in YYYY-MM-DD format")
            elif parsed_date < date.today():
                errors.append("date must not be in the past")
            else:
                cleaned["date"] = parsed_date.isoformat()

    if not partial or "description" in payload:
        description = payload.get("description", "")
        if description is None:
            description = ""
        if not isinstance(description, str):
            errors.append("description must be a string")
        else:
            cleaned["description"] = description.strip()

    return errors, cleaned


def filter_events(events: list[dict], filters) -> tuple[Optional[list[dict]], list[str]]:
    errors: list[str] = []
    search_query = (filters.get("q") or "").strip().lower()
    status = (filters.get("status") or "all").strip().lower()
    from_date_text = (filters.get("from") or "").strip()
    to_date_text = (filters.get("to") or "").strip()

    parsed_from = parse_date(from_date_text) if from_date_text else None
    parsed_to = parse_date(to_date_text) if to_date_text else None

    if from_date_text and not parsed_from:
        errors.append("from must be in YYYY-MM-DD format")
    if to_date_text and not parsed_to:
        errors.append("to must be in YYYY-MM-DD format")
    if parsed_from and parsed_to and parsed_from > parsed_to:
        errors.append("from must be earlier than or equal to to")
    if status not in {"all", "upcoming", "today", "past"}:
        errors.append("status must be one of: all, upcoming, today, past")

    if errors:
        return None, errors

    filtered_events = sort_events(events)
    today_text = date.today().isoformat()

    if search_query:
        filtered_events = [
            event
            for event in filtered_events
            if search_query in event["title"].lower() or search_query in event["description"].lower()
        ]

    if parsed_from:
        filtered_events = [event for event in filtered_events if event["date"] >= parsed_from.isoformat()]
    if parsed_to:
        filtered_events = [event for event in filtered_events if event["date"] <= parsed_to.isoformat()]

    if status == "upcoming":
        filtered_events = [event for event in filtered_events if event["date"] >= today_text]
    elif status == "today":
        filtered_events = [event for event in filtered_events if event["date"] == today_text]
    elif status == "past":
        filtered_events = [event for event in filtered_events if event["date"] < today_text]

    return filtered_events, []


def create_app(test_config: Optional[dict] = None) -> Flask:
    app = Flask(__name__, static_folder="static")
    base_dir = Path(__file__).resolve().parent

    app.config.from_mapping(
        DATA_FILE=base_dir / "data" / "events.json",
        JSON_SORT_KEYS=False,
    )

    if test_config:
        app.config.update(test_config)

    storage_lock = Lock()

    def data_file() -> Path:
        return Path(app.config["DATA_FILE"])

    def ensure_data_file() -> None:
        path = data_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("[]\n", encoding="utf-8")

    def load_events() -> list[dict]:
        ensure_data_file()
        raw_text = data_file().read_text(encoding="utf-8").strip()
        if not raw_text:
            return []

        try:
            loaded_events = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Event storage file contains invalid JSON") from exc

        if not isinstance(loaded_events, list):
            raise RuntimeError("Event storage file must contain a list")

        normalized_events: list[dict] = []
        for item in loaded_events:
            if not isinstance(item, dict):
                raise RuntimeError("Each stored event must be a JSON object")

            item_id = item.get("id")
            title = item.get("title")
            event_date = item.get("date")
            description = item.get("description", "")

            parsed_date = parse_date(event_date) if isinstance(event_date, str) else None
            if not isinstance(item_id, int) or item_id < 1:
                raise RuntimeError("Each stored event must have a positive integer id")
            if not isinstance(title, str) or not title.strip():
                raise RuntimeError("Each stored event must have a non-empty title")
            if not parsed_date:
                raise RuntimeError("Each stored event must have a valid date")
            if description is None:
                description = ""
            if not isinstance(description, str):
                raise RuntimeError("Each stored event description must be a string")

            normalized_events.append(
                {
                    "id": item_id,
                    "title": title.strip(),
                    "date": parsed_date.isoformat(),
                    "description": description.strip(),
                }
            )

        return sort_events(normalized_events)

    def save_events(events: list[dict]) -> None:
        ensure_data_file()
        ordered_events = sort_events(events)
        file_path = data_file()
        temp_path = file_path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(ordered_events, indent=2) + "\n", encoding="utf-8")
        temp_path.replace(file_path)

    def next_event_id(events: list[dict]) -> int:
        return max((event["id"] for event in events), default=0) + 1

    def find_event(events: list[dict], event_id: int) -> tuple[Optional[int], Optional[dict]]:
        for index, event in enumerate(events):
            if event["id"] == event_id:
                return index, event
        return None, None

    @app.get("/")
    def serve_frontend():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/health")
    def health_check():
        with storage_lock:
            events = load_events()
        return jsonify({"status": "ok", "events": len(events)}), 200

    @app.get("/events")
    def get_events():
        with storage_lock:
            events = load_events()

        filtered_events, errors = filter_events(events, request.args)
        if errors:
            return jsonify({"errors": errors}), 400

        return jsonify(filtered_events), 200

    @app.get("/events/<int:event_id>")
    def get_event(event_id: int):
        with storage_lock:
            events = load_events()

        _, event = find_event(events, event_id)
        if event is None:
            return jsonify({"error": "Event not found"}), 404

        return jsonify(event), 200

    @app.post("/events")
    def create_event():
        request_data = request.get_json(silent=True)
        if request_data is None:
            return jsonify({"error": "Invalid JSON or missing request body"}), 400

        errors, cleaned_data = validate_event_payload(request_data)
        if errors:
            return jsonify({"errors": errors}), 400

        with storage_lock:
            events = load_events()
            new_event = {"id": next_event_id(events), **cleaned_data}
            events.append(new_event)
            save_events(events)

        app.logger.info("Event created: %s", new_event)
        return jsonify(new_event), 201

    @app.put("/events/<int:event_id>")
    def replace_event(event_id: int):
        request_data = request.get_json(silent=True)
        if request_data is None:
            return jsonify({"error": "Invalid JSON or missing request body"}), 400

        errors, cleaned_data = validate_event_payload(request_data)
        if errors:
            return jsonify({"errors": errors}), 400

        with storage_lock:
            events = load_events()
            event_index, existing_event = find_event(events, event_id)
            if existing_event is None:
                return jsonify({"error": "Event not found"}), 404

            updated_event = {"id": event_id, **cleaned_data}
            events[event_index] = updated_event
            save_events(events)

        app.logger.info("Event replaced: %s", updated_event)
        return jsonify(updated_event), 200

    @app.patch("/events/<int:event_id>")
    def update_event(event_id: int):
        request_data = request.get_json(silent=True)
        if request_data is None:
            return jsonify({"error": "Invalid JSON or missing request body"}), 400

        errors, cleaned_data = validate_event_payload(request_data, partial=True)
        if errors:
            return jsonify({"errors": errors}), 400

        with storage_lock:
            events = load_events()
            event_index, existing_event = find_event(events, event_id)
            if existing_event is None:
                return jsonify({"error": "Event not found"}), 404

            updated_event = {**existing_event, **cleaned_data}
            events[event_index] = updated_event
            save_events(events)

        app.logger.info("Event updated: %s", updated_event)
        return jsonify(updated_event), 200

    @app.delete("/events/<int:event_id>")
    def delete_event(event_id: int):
        with storage_lock:
            events = load_events()
            event_index, existing_event = find_event(events, event_id)
            if existing_event is None:
                return jsonify({"error": "Event not found"}), 404

            events.pop(event_index)
            save_events(events)

        app.logger.info("Event deleted: %s", existing_event)
        return jsonify({"message": "Event deleted", "id": event_id}), 200

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.exception(error)
        return jsonify({"error": "Internal server error"}), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
