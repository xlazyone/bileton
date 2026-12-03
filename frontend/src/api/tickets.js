import { request } from './client'

const validationMessages = {
  expired: 'Срок действия билета истёк.',
  already_used: 'Билет уже использован.',
  fake: 'QR-код недействителен или билет не найден.',
}

export async function payForBooking(bookingId) {
  const data = await request(`/api/bookings/${encodeURIComponent(bookingId)}/pay`, {
    method: 'POST',
    auth: true,
  })
  return { id: data.ticket_id, qrImage: data.qr_code_base64 }
}

export async function validateTicket(qrToken) {
  try {
    const data = await request('/api/tickets/validate', {
      method: 'POST',
      body: { qr_token: qrToken },
      auth: true,
    })
    return { valid: true, movie: data.movie_title, seat: data.seat, startsAt: new Date(data.starts_at) }
  } catch (error) {
    const reason = error.details?.reason
    if (!Object.hasOwn(validationMessages, reason)) throw error
    return { valid: false, message: validationMessages[reason] }
  }
}
