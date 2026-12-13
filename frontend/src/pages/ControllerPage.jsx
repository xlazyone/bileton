import { useCallback, useEffect, useRef, useState } from 'react'
import { validateTicket } from '../api/tickets'
import Alert from '../components/Alert'
import QrCamera from '../components/QrCamera'
import { useAuth } from '../hooks/useAuth'
import { useTicketSound } from '../hooks/useTicketSound'
import { readQrFile } from '../utils/qrReader'
import { formatDateTime } from '../utils/schedule'

const MAX_TOKEN_LENGTH = 4096
const SUCCESS_RESET_DELAY_MS = 3000

export default function ControllerPage() {
  const { user } = useAuth()
  const [token, setToken] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const [camera, setCamera] = useState(false)
  const [readingFile, setReadingFile] = useState(false)
  const inputRef = useRef(null)
  const prepareSound = useTicketSound(result)

  useEffect(() => {
    if (!result?.valid) return

    const timer = setTimeout(() => {
      setResult(null)
      setToken('')
    }, SUCCESS_RESET_DELAY_MS)

    return () => clearTimeout(timer)
  }, [result])

  const handleScannedToken = useCallback((value) => {
    setCamera(false)
    setResult(null)
    if (value.length > MAX_TOKEN_LENGTH) {
      setToken('')
      setError('QR-код слишком длинный для билета.')
      return
    }
    setToken(value)
    setError('')
    inputRef.current?.focus()
  }, [])

  const handleCameraError = useCallback((message) => {
    setCamera(false)
    setError(message)
  }, [])

  function toggleCamera() {
    if (camera) {
      setCamera(false)
      return
    }
    setResult(null)
    setToken('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Камера недоступна. Откройте страницу на localhost или по HTTPS либо выберите файл.')
      return
    }
    setError('')
    setCamera(true)
  }

  async function handleFile(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setReadingFile(true)
    setResult(null)
    setToken('')
    setError('')
    try {
      const value = await readQrFile(file)
      if (value) handleScannedToken(value)
      else setError('На изображении не найден QR-код.')
    } catch {
      setError('Не удалось прочитать изображение.')
    } finally {
      setReadingFile(false)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    const value = token.trim()
    if (!value || busyRef.current || camera || readingFile) return
    busyRef.current = true
    setBusy(true)
    setResult(null)
    setError('')
    prepareSound()
    try {
      setResult(await validateTicket(value))
    } catch (error) {
      setError(error.message || 'Не удалось проверить билет.')
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  return (
    <section className="panel">
      <h1 className="panel__title">Панель контроллера</h1>
      <p className="panel__text">Вы вошли как {user.full_name || user.email}.</p>
      <form className="controller-form" onSubmit={handleSubmit}>
        <div className="controller-tools">
          <button type="button" className="button button--ghost" onClick={toggleCamera} disabled={busy || readingFile}>
            {camera ? 'Выключить камеру' : 'Включить камеру'}
          </button>
          <div className="field">
            <label className="field__label" htmlFor="qr-file">Изображение QR</label>
            <input id="qr-file" type="file" accept="image/*" onChange={handleFile} disabled={busy || camera || readingFile} />
          </div>
        </div>
        {camera && <QrCamera onRead={handleScannedToken} onError={handleCameraError} />}
        {readingFile && <p role="status">Читаем QR из файла…</p>}
        <div className="field">
          <label className="field__label" htmlFor="qr-token">Код билета</label>
          <input
            ref={inputRef}
            id="qr-token"
            className="field__input"
            value={token}
            onChange={(event) => {
              setToken(event.target.value)
              setResult(null)
              setError('')
            }}
            maxLength={MAX_TOKEN_LENGTH}
            autoComplete="off"
            spellCheck={false}
            disabled={busy || camera || readingFile}
          />
        </div>
        <button type="submit" className="button button--primary" disabled={!token.trim() || busy || camera || readingFile}>
          {busy ? 'Проверяем…' : 'Проверить и погасить билет'}
        </button>
      </form>
      {error && <Alert>{error}</Alert>}
      {result?.valid && (
        <Alert variant="success">
          <strong>Проход разрешён. Билет погашен.</strong>
          <p>{[result.movie, result.seat, formatDateTime(result.startsAt)].filter(Boolean).join(' · ')}</p>
        </Alert>
      )}
      {result && !result.valid && <Alert>{result.message}</Alert>}
    </section>
  )
}
