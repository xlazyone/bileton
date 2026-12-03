import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { AuthContext } from '../src/context/authContext'
import ProfilePage from '../src/pages/ProfilePage'

vi.mock('../src/config', async (importOriginal) => ({
  ...await importOriginal(),
  USE_MOCKS: false,
}))

afterEach(() => vi.unstubAllGlobals())

function json(data) {
  return { ok: true, status: 200, json: async () => data }
}

it('открывает сохранённый сервером QR и показывает проход после обновления', async () => {
  localStorage.setItem('bileton_access_token', 'viewer.token')
  const ticket = {
    id: 'ticket-from-another-browser', status: 'paid', movie_title: 'Код доступа',
    hall_name: 'Зал 2', seat: 'Ряд 1, Место 2', starts_at: '2026-12-10T19:00:00Z',
    paid_at: '2026-12-09T19:00:00Z', used_at: null, qr_available: true,
  }
  const qrImage = 'data:image/png;base64,aGVsbG8='
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(json([ticket]))
    .mockResolvedValueOnce(json({ qr_code_base64: qrImage }))
    .mockResolvedValueOnce(json([{ ...ticket, status: 'used', used_at: ticket.paid_at, qr_available: false }]))
  vi.stubGlobal('fetch', fetchMock)
  const user = userEvent.setup()
  render(
    <MemoryRouter>
      <AuthContext.Provider value={{ user: { id: 'viewer', email: 'viewer@test.ru', role: 'viewer' } }}>
        <ProfilePage />
      </AuthContext.Provider>
    </MemoryRouter>,
  )

  await user.click(await screen.findByRole('button', { name: 'Показать QR' }))
  expect(await screen.findByRole('img', { name: /QR-билет: Код доступа/ })).toHaveAttribute('src', qrImage)
  expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/tickets\/mine$/)
  expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/tickets\/ticket-from-another-browser\/qr$/)
  expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe('Bearer viewer.token')

  await user.click(screen.getByRole('button', { name: 'Просмотры' }))
  expect(screen.getByText('Проходов пока нет')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Обновить историю' }))
  expect(await screen.findByText('Проход подтверждён')).toBeInTheDocument()
  expect(screen.getByText('Проход по QR')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Показать QR' })).not.toBeInTheDocument()
})
