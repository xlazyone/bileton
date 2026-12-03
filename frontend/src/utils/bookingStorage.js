// The seat map reports ownership but does not return the booking ID needed for payment.
export function bookingStorageKey(userId, sessionId) {
  return `bileton_bookings:${userId}:${sessionId}`
}

export function readBookingIds(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? {}
  } catch {
    return {}
  }
}

export function saveBookingIds(key, bookings) {
  try {
    localStorage.setItem(key, JSON.stringify(bookings))
  } catch {
    // Payment still works for bookings created in the current tab.
  }
}
