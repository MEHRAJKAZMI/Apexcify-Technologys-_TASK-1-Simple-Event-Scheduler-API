# Event Desk

Event Desk is a small full-stack Flask project for managing scheduled events.
It includes persistent storage, a browser UI for end-to-end event management,
CRUD API endpoints, and automated tests.

## Features

- Persistent JSON storage at `data/events.json`
- REST API with create, read, update, delete, and filter support
- Browser UI for adding, editing, deleting, searching, and filtering events
- Validation for required fields and past dates
- Testable app factory with a `unittest` suite

## Requirements

- Python 3.9+
- pip

## Setup

1. Create and activate a virtual environment:

```bash
python -m venv .venv
.venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
python app.py
```

The app listens on `http://localhost:5000`.

## Frontend

Open `http://localhost:5000/` to use the Event Desk interface. The page lets you:

- create new events
- edit existing events
- delete events
- search events by title or description
- filter events by status

## API

### `GET /health`

Basic health check.

### `GET /events`

Returns all events sorted by date ascending.

Optional query parameters:

- `q`: search in title and description
- `status`: `all`, `upcoming`, `today`, or `past`
- `from`: lower date bound in `YYYY-MM-DD`
- `to`: upper date bound in `YYYY-MM-DD`

### `GET /events/<id>`

Returns a single event by id.

### `POST /events`

Creates an event.

```json
{
  "title": "Project kickoff",
  "date": "2026-04-02",
  "description": "Initial planning meeting"
}
```

### `PUT /events/<id>`

Replaces an existing event.

### `PATCH /events/<id>`

Partially updates an existing event.

### `DELETE /events/<id>`

Deletes an event.

## Validation

- `title` must be a non-empty string
- `date` must use `YYYY-MM-DD`
- `date` cannot be in the past
- `description` must be a string when provided

## Running Tests

```bash
python -m unittest discover -s tests -v
```
