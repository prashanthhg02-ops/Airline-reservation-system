const originSelect = document.querySelector("#origin");
const destinationSelect = document.querySelector("#destination");
const searchForm = document.querySelector("#search-form");
const travelDate = document.querySelector("#travel-date");
const flightList = document.querySelector("#flight-list");
const resultsSection = document.querySelector("#results-section");
const bookingDialog = document.querySelector("#booking-dialog");
const bookingForm = document.querySelector("#booking-form");

let selectedFlight = null;

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Something went wrong.");
  return payload;
}

function localDateString(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

async function loadAirports() {
  const airports = await request("/api/airports");
  for (const airport of airports) {
    const option = new Option(`${airport.city} (${airport.code})`, airport.code);
    originSelect.add(option.cloneNode(true));
    destinationSelect.add(option);
  }
  originSelect.value = "DEL";
  destinationSelect.value = "BOM";
}

function formatTime(value) {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function formatFare(cents) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(cents / 100);
}

function renderFlights(flights) {
  flightList.replaceChildren();
  document.querySelector("#results-count").textContent =
    `${flights.length} ${flights.length === 1 ? "flight" : "flights"}`;
  if (!flights.length) {
    flightList.innerHTML = '<div class="empty-state">No flights on this route and date. Try another day or destination.</div>';
    return;
  }

  for (const flight of flights) {
    const card = document.createElement("article");
    card.className = "flight-card";
    const flightNumber = document.createElement("div");
    flightNumber.innerHTML = `<span class="flight-number">${escapeHtml(flight.flight_number)} · Skylane</span>`;
    const route = document.createElement("div");
    route.className = "flight-route";
    route.innerHTML = `<div><span class="flight-time">${formatTime(flight.departure_at)}</span><span class="flight-code">${escapeHtml(flight.origin_code)}</span></div>
      <span class="flight-duration">direct ·······→</span>
      <div><span class="flight-time">${formatTime(flight.arrival_at)}</span><span class="flight-code">${escapeHtml(flight.destination_code)}</span></div>`;
    const price = document.createElement("div");
    price.className = "flight-price";
    price.innerHTML = `${formatFare(flight.base_fare_cents)}<small>${flight.seats_available} seats left</small>`;
    const button = document.createElement("button");
    button.className = "primary-button";
    button.type = "button";
    button.textContent = flight.seats_available > 0 ? "Choose" : "Full";
    button.disabled = flight.seats_available < 1;
    button.addEventListener("click", () => openBooking(flight));
    card.append(flightNumber, route, price, button);
    flightList.append(card);
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#search-error");
  error.textContent = "";
  if (originSelect.value === destinationSelect.value) {
    error.textContent = "Choose two different cities.";
    return;
  }
  const query = new URLSearchParams({
    origin: originSelect.value,
    destination: destinationSelect.value,
    date: travelDate.value,
  });
  try {
    const flights = await request(`/api/flights?${query}`);
    document.querySelector("#results-title").textContent =
      `${originSelect.selectedOptions[0].text.split(" (")[0]} to ${destinationSelect.selectedOptions[0].text.split(" (")[0]}`;
    renderFlights(flights);
    resultsSection.classList.remove("hidden");
    resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (requestError) {
    error.textContent = requestError.message;
  }
});

async function openBooking(flight) {
  selectedFlight = flight;
  document.querySelector("#booking-error").textContent = "";
  document.querySelector("#selected-flight-summary").textContent =
    `${flight.flight_number} · ${flight.origin_code} → ${flight.destination_code} · ${formatFare(flight.base_fare_cents)}`;
  try {
    const seats = await request(`/api/flights/${flight.flight_id}/seats`);
    const seatChoice = document.querySelector("#seat-choice");
    seatChoice.replaceChildren();
    for (const seat of seats.filter((item) => item.available)) {
      seatChoice.add(new Option(seat.seat_number, seat.seat_number));
    }
    if (!seatChoice.options.length) {
      throw new Error("All seats on this flight have just been booked. Please search again.");
    }
    bookingDialog.showModal();
  } catch (error) {
    document.querySelector("#booking-error").textContent = error.message;
    bookingDialog.showModal();
  }
}

document.querySelector(".dialog-close").addEventListener("click", () => bookingDialog.close());

bookingForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!selectedFlight) return;
  const error = document.querySelector("#booking-error");
  error.textContent = "";
  const submitButton = bookingForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const booking = await request("/api/bookings", {
      method: "POST",
      body: JSON.stringify({
        flight_id: selectedFlight.flight_id,
        seat_number: document.querySelector("#seat-choice").value,
        full_name: document.querySelector("#passenger-name").value,
        email: document.querySelector("#passenger-email").value,
      }),
    });
    bookingDialog.close();
    document.querySelector("#booking-reference").value = booking.booking_reference;
    showBooking(booking);
    document.querySelector("#booking-details").scrollIntoView({ behavior: "smooth", block: "center" });
    searchForm.requestSubmit();
  } catch (requestError) {
    error.textContent = requestError.message;
  } finally {
    submitButton.disabled = false;
  }
});

function showBooking(booking) {
  const details = document.querySelector("#booking-details");
  details.innerHTML = `<strong>${booking.status === "CONFIRMED" ? "You're all set!" : "Booking cancelled"}</strong><br>
    ${escapeHtml(booking.booking_reference)} · ${escapeHtml(booking.flight_number)} · Seat ${escapeHtml(booking.seat_number)}<br>
    ${escapeHtml(booking.origin_code)} → ${escapeHtml(booking.destination_code)} · ${escapeHtml(booking.full_name)}
    ${booking.status === "CONFIRMED" ? '<br><button type="button" id="cancel-booking">Cancel reservation</button>' : ""}`;
  details.classList.remove("hidden");
  const cancelButton = document.querySelector("#cancel-booking");
  if (cancelButton) {
    cancelButton.addEventListener("click", async () => {
      if (!window.confirm("Cancel this reservation?")) return;
      try {
        const cancelled = await request(
          `/api/bookings/${encodeURIComponent(booking.booking_reference)}/cancel`,
          { method: "POST", body: "{}" },
        );
        showBooking(cancelled);
      } catch (error) {
        document.querySelector("#lookup-error").textContent = error.message;
      }
    });
  }
}

document.querySelector("#lookup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#lookup-error");
  error.textContent = "";
  document.querySelector("#booking-details").classList.add("hidden");
  try {
    const reference = document.querySelector("#booking-reference").value.trim();
    const booking = await request(`/api/bookings?reference=${encodeURIComponent(reference)}`);
    showBooking(booking);
  } catch (requestError) {
    error.textContent = requestError.message;
  }
});

travelDate.min = localDateString(new Date());
travelDate.value = localDateString(new Date(Date.now() + 24 * 60 * 60 * 1000));
loadAirports().catch((error) => {
  document.querySelector("#search-error").textContent = error.message;
});
