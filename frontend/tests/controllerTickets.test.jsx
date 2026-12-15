import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import App from '../src/App'
import AuthProvider from '../src/context/AuthProvider'

const controllerToken = 'mock-token.00000000-0000-4000-8000-000000000002'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function validTicket(movieTitle) {
  return {
    ok: true, status: 200, json: async () => ({
      status: 'valid', movie_title: movieTitle, seat: 'Ряд 1, Место 2',
      starts_at: '2026-12-10T19:00:00Z',
    }),
  }
}

async function renderController(fetchMock) {
  localStorage.setItem('bileton_access_token', controllerToken)
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter initialEntries={['/controller']}>
      <AuthProvider><App /></AuthProvider>
    </MemoryRouter>,
  )

  const input = await screen.findByLabelText('Код билета')
  const validate = screen.getByRole('button', { name: 'Проверить и погасить билет' })
  vi.useFakeTimers()
  return { input, validate }
}

async function submitTicket(validate) {
  await act(async () => fireEvent.click(validate))
}

it('сбрасывает успешный результат через 3 секунды и отклоняет повторный проход', async () => {
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(validTicket('Код доступа'))
    .mockResolvedValueOnce({
      ok: false, status: 409, json: async () => ({ status: 'invalid', reason: 'already_used' }),
    })
  const { input, validate } = await renderController(fetchMock)

  fireEvent.change(input, { target: { value: ' test.jwt.token ' } })
  await submitTicket(validate)
  expect(screen.getByRole('status')).toHaveTextContent('Код доступа · Ряд 1, Место 2')
  const [[url, options]] = fetchMock.mock.calls
  expect(url).toMatch(/\/api\/tickets\/validate$/)
  expect(options.headers.Authorization).toBe(`Bearer ${controllerToken}`)
  expect(JSON.parse(options.body)).toEqual({ qr_token: 'test.jwt.token' })

  act(() => vi.advanceTimersByTime(2999))
  expect(screen.getByRole('status')).toHaveTextContent('Проход разрешён')
  expect(input).toHaveValue(' test.jwt.token ')

  act(() => vi.advanceTimersByTime(1))
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  expect(input).toBeEnabled()
  expect(input).toHaveValue('')
  expect(validate).toBeDisabled()
  expect(fetchMock).toHaveBeenCalledTimes(1)

  fireEvent.change(input, { target: { value: 'test.jwt.token' } })
  await submitTicket(validate)
  act(() => vi.advanceTimersByTime(3000))
  expect(screen.getByRole('alert')).toHaveTextContent('Билет уже использован.')
  expect(input).toHaveValue('test.jwt.token')
})

it('сохраняет новый код, если его ввели до окончания таймера', async () => {
  const fetchMock = vi.fn().mockResolvedValueOnce(validTicket('Код доступа'))
  const { input, validate } = await renderController(fetchMock)

  fireEvent.change(input, { target: { value: 'first.jwt.token' } })
  await submitTicket(validate)
  act(() => vi.advanceTimersByTime(1000))

  fireEvent.change(input, { target: { value: 'second.jwt.token' } })
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  act(() => vi.advanceTimersByTime(2000))
  expect(input).toHaveValue('second.jwt.token')
  expect(validate).toBeEnabled()
})

it('отсчитывает три секунды отдельно для каждого успешного прохода', async () => {
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(validTicket('Первый фильм'))
    .mockResolvedValueOnce(validTicket('Второй фильм'))
  const { input, validate } = await renderController(fetchMock)

  fireEvent.change(input, { target: { value: 'first.jwt.token' } })
  await submitTicket(validate)
  expect(screen.getByRole('status')).toHaveTextContent('Первый фильм')
  act(() => vi.advanceTimersByTime(1000))

  fireEvent.change(input, { target: { value: 'second.jwt.token' } })
  await submitTicket(validate)
  act(() => vi.advanceTimersByTime(2000))
  expect(screen.getByRole('status')).toHaveTextContent('Второй фильм')
  expect(input).toHaveValue('second.jwt.token')

  act(() => vi.advanceTimersByTime(1000))
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  expect(input).toHaveValue('')
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

function mockTicketAudio() {
  const tones = []
  const context = {
    state: 'suspended',
    currentTime: 0,
    destination: {},
    resume: vi.fn(async () => { context.state = 'running' }),
    close: vi.fn().mockResolvedValue(),
    createOscillator() {
      const tone = { frequency: {}, start: vi.fn(), stop: vi.fn(), connect: vi.fn() }
      tones.push(tone)
      return tone
    },
    createGain: () => ({
      gain: { setValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() },
      connect: vi.fn(),
    }),
  }
  vi.stubGlobal('AudioContext', function AudioContext() { return context })
  return { context, tones }
}

it('подаёт разные сигналы для прохода и отказа и освобождает звук при выходе', async () => {
  const { context, tones } = mockTicketAudio()
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(validTicket('Код доступа'))
    .mockResolvedValueOnce({
      ok: false, status: 409, json: async () => ({ status: 'invalid', reason: 'already_used' }),
    })
  const { input, validate } = await renderController(fetchMock)

  fireEvent.change(input, { target: { value: 'test.jwt.token' } })
  expect(tones).toHaveLength(0)
  await submitTicket(validate)
  expect(screen.getByRole('status')).toHaveTextContent('Проход разрешён')
  expect(context.resume).toHaveBeenCalledBefore(fetchMock)
  expect(tones.map((tone) => tone.frequency.value)).toEqual([660, 880])
  expect(tones.every((tone) => tone.start.mock.calls.length === 1)).toBe(true)

  await submitTicket(validate)
  expect(screen.getByRole('alert')).toHaveTextContent('Билет уже использован.')
  expect(tones.map((tone) => tone.frequency.value)).toEqual([660, 880, 180])
  expect(tones[2].start).toHaveBeenCalledOnce()

  fireEvent.click(screen.getByRole('button', { name: 'Выйти' }))
  expect(context.close).toHaveBeenCalledOnce()
})

it('показывает вердикт при заблокированном звуке и не гудит при сбое связи', async () => {
  const { context, tones } = mockTicketAudio()
  context.resume.mockRejectedValueOnce(new Error('Audio blocked'))
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(validTicket('Код доступа'))
    .mockRejectedValueOnce(new Error('Offline'))
  const { input, validate } = await renderController(fetchMock)

  fireEvent.change(input, { target: { value: 'test.jwt.token' } })
  await submitTicket(validate)
  expect(screen.getByRole('status')).toHaveTextContent('Проход разрешён')
  expect(tones).toHaveLength(0)

  await submitTicket(validate)
  expect(context.state).toBe('running')
  expect(screen.getByRole('alert')).toHaveTextContent('Не удалось связаться с сервером')
  expect(tones).toHaveLength(0)
})
