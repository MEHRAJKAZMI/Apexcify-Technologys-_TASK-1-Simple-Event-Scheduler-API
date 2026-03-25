const state = {
  events: [],
  editingId: null,
  searchQuery: "",
  filter: "all",
};

const elements = {
  form: document.getElementById("event-form"),
  formTitle: document.getElementById("form-title"),
  title: document.getElementById("title"),
  date: document.getElementById("date"),
  description: document.getElementById("description"),
  submitButton: document.getElementById("submit-btn"),
  cancelButton: document.getElementById("cancel-btn"),
  status: document.getElementById("status"),
  search: document.getElementById("search"),
  filter: document.getElementById("filter"),
  eventsList: document.getElementById("events-list"),
  totalEvents: document.getElementById("total-events"),
  upcomingEvents: document.getElementById("upcoming-events"),
  nextEvent: document.getElementById("next-event"),
};

function todayString() {
  return new Date().toISOString().split("T")[0];
}

function escapeHtml(value = "") {
  return value.replace(/[&<>"']/g, (character) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return entities[character];
  });
}

function formatDate(value) {
  const parsed = new Date(`${value}T00:00:00`);
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(parsed);
}

function extractErrorMessage(payload) {
  return [...(payload.errors || []), payload.error].filter(Boolean).join(" ");
}

function setStatus(message, type) {
  if (!message) {
    elements.status.textContent = "";
    elements.status.className = "status hidden";
    return;
  }

  elements.status.textContent = message;
  elements.status.className = `status ${type}`;
}

function resetForm() {
  state.editingId = null;
  elements.form.reset();
  elements.date.min = todayString();
  elements.formTitle.textContent = "Add a new event";
  elements.submitButton.textContent = "Add event";
  elements.cancelButton.classList.add("hidden");
}

function startEditing(event) {
  state.editingId = event.id;
  elements.formTitle.textContent = "Edit selected event";
  elements.submitButton.textContent = "Save changes";
  elements.cancelButton.classList.remove("hidden");
  elements.title.value = event.title;
  elements.date.value = event.date;
  elements.description.value = event.description || "";
  elements.title.focus();
  setStatus("", "");
}

function buildVisibleEvents() {
  const today = todayString();
  return state.events.filter((event) => {
    const matchesSearch =
      !state.searchQuery ||
      event.title.toLowerCase().includes(state.searchQuery) ||
      event.description.toLowerCase().includes(state.searchQuery);

    if (!matchesSearch) {
      return false;
    }

    if (state.filter === "upcoming") {
      return event.date >= today;
    }
    if (state.filter === "today") {
      return event.date === today;
    }
    if (state.filter === "past") {
      return event.date < today;
    }
    return true;
  });
}

function renderSummary() {
  const today = todayString();
  const upcoming = state.events.filter((event) => event.date >= today);
  const nextEvent = upcoming[0];

  elements.totalEvents.textContent = String(state.events.length);
  elements.upcomingEvents.textContent = String(upcoming.length);
  elements.nextEvent.textContent = nextEvent
    ? `${nextEvent.title} - ${formatDate(nextEvent.date)}`
    : "Nothing scheduled";
}

function renderEvents() {
  const visibleEvents = buildVisibleEvents();
  renderSummary();

  if (visibleEvents.length === 0) {
    const emptyTitle =
      state.events.length === 0 ? "No events yet" : "No events match this filter";
    const emptyCopy =
      state.events.length === 0
        ? "Add your first event to populate the schedule."
        : "Adjust the search or filter to see more items.";

    elements.eventsList.innerHTML = `
      <div class="empty-state">
        <h3>${emptyTitle}</h3>
        <p>${emptyCopy}</p>
      </div>
    `;
    return;
  }

  const today = todayString();
  elements.eventsList.innerHTML = visibleEvents
    .map((event) => {
      const description = event.description
        ? escapeHtml(event.description)
        : "No description provided.";
      const descriptionClass = event.description ? "event-description" : "event-description muted";
      const pastClass = event.date < today ? "is-past" : "";

      return `
        <article class="event-card ${pastClass}">
          <div class="event-topline">
            <div>
              <h3>${escapeHtml(event.title)}</h3>
              <span class="event-date">${formatDate(event.date)}</span>
            </div>
            <div class="event-actions">
              <button class="action-button" type="button" data-action="edit" data-id="${event.id}">
                Edit
              </button>
              <button class="action-button danger" type="button" data-action="delete" data-id="${event.id}">
                Delete
              </button>
            </div>
          </div>
          <p class="${descriptionClass}">${description}</p>
        </article>
      `;
    })
    .join("");
}

async function loadEvents() {
  elements.eventsList.innerHTML = `
    <div class="empty-state">
      <h3>Loading events</h3>
      <p>The scheduler is preparing your timeline.</p>
    </div>
  `;

  try {
    const response = await fetch("/events");
    const payload = await response.json();

    if (!response.ok) {
      throw new Error(extractErrorMessage(payload) || "Could not load events.");
    }

    state.events = payload;
    renderEvents();
  } catch (error) {
    elements.eventsList.innerHTML = `
      <div class="empty-state">
        <h3>Unable to load events</h3>
        <p>${escapeHtml(error.message || "The request failed.")}</p>
      </div>
    `;
  }
}

async function submitForm(event) {
  event.preventDefault();
  setStatus("", "");
  elements.submitButton.disabled = true;

  const payload = {
    title: elements.title.value.trim(),
    date: elements.date.value,
    description: elements.description.value.trim(),
  };

  const editing = Number.isInteger(state.editingId);
  const url = editing ? `/events/${state.editingId}` : "/events";
  const method = editing ? "PUT" : "POST";

  try {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();

    if (!response.ok) {
      throw new Error(extractErrorMessage(result) || "Could not save the event.");
    }

    resetForm();
    setStatus(editing ? "Event updated successfully." : "Event created successfully.", "success");
    await loadEvents();
  } catch (error) {
    setStatus(error.message || "Could not save the event.", "error");
  } finally {
    elements.submitButton.disabled = false;
  }
}

async function deleteEvent(eventId) {
  const targetEvent = state.events.find((event) => event.id === eventId);
  if (!targetEvent) {
    return;
  }

  const confirmed = window.confirm(`Delete "${targetEvent.title}"?`);
  if (!confirmed) {
    return;
  }

  try {
    const response = await fetch(`/events/${eventId}`, { method: "DELETE" });
    const result = await response.json();

    if (!response.ok) {
      throw new Error(extractErrorMessage(result) || "Could not delete the event.");
    }

    if (state.editingId === eventId) {
      resetForm();
    }

    setStatus("Event deleted successfully.", "success");
    await loadEvents();
  } catch (error) {
    setStatus(error.message || "Could not delete the event.", "error");
  }
}

elements.form.addEventListener("submit", submitForm);

elements.cancelButton.addEventListener("click", () => {
  resetForm();
  setStatus("", "");
});

elements.search.addEventListener("input", (event) => {
  state.searchQuery = event.target.value.trim().toLowerCase();
  renderEvents();
});

elements.filter.addEventListener("change", (event) => {
  state.filter = event.target.value;
  renderEvents();
});

elements.eventsList.addEventListener("click", (event) => {
  const actionButton = event.target.closest("button[data-action]");
  if (!actionButton) {
    return;
  }

  const eventId = Number(actionButton.dataset.id);
  const matchingEvent = state.events.find((item) => item.id === eventId);
  if (!matchingEvent) {
    return;
  }

  if (actionButton.dataset.action === "edit") {
    startEditing(matchingEvent);
    return;
  }

  if (actionButton.dataset.action === "delete") {
    deleteEvent(eventId);
  }
});

resetForm();
loadEvents();
