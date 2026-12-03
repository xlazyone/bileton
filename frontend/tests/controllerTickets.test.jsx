import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import App from '../src/App'
import AuthProvider from '../src/context/AuthProvider'

afterEach(() => vi.unstubAllGlobals())

it('контроллер гасит QR, видит результат и получает отказ при повторном проходе', async () => {
  const token = 'mock-token.00000000-0000-4000-8000-000000000002'
  localStorage.setItem('bileton_access_token', token)
  const fetchMock = vi.fn()
    .mockResolvedValueOnce({
      ok: true, status: 200, json: async () => ({
        status: 'valid', movie_title: 'Код доступа', seat: 'Ряд 1, Место 2',
        starts_at: '2026-12-10T19:00:00Z',
      }),
    })
    .mockResolvedValueOnce({
      ok: false, status: 409, json: async () => ({ status: 'invalid', reason: 'already_used' }),
    })
  vi.stubGlobal('fetch', fetchMock)
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={['/controller']}>
      <AuthProvider><App /></AuthProvider>
    </MemoryRouter>,
  )

  await user.type(await screen.findByLabelText('Код билета'), ' test.jwt.token ')
  const validate = screen.getByRole('button', { name: 'Проверить и погасить билет' })
  await user.click(validate)
  expect(await screen.findByRole('status')).toHaveTextContent('Код доступа · Ряд 1, Место 2')
  const [[url, options]] = fetchMock.mock.calls
  expect(url).toMatch(/\/api\/tickets\/validate$/)
  expect(options.headers.Authorization).toBe(`Bearer ${token}`)
  expect(JSON.parse(options.body)).toEqual({ qr_token: 'test.jwt.token' })

  await user.click(validate)
  expect(await screen.findByRole('alert')).toHaveTextContent('Билет уже использован.')
})
