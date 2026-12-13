import { useEffect, useRef } from 'react'

function playTone(context, type, frequency, start, duration, volume) {
  const tone = context.createOscillator()
  const gain = context.createGain()
  const end = start + duration

  tone.type = type
  tone.frequency.value = frequency
  gain.gain.setValueAtTime(0, start)
  gain.gain.linearRampToValueAtTime(volume, start + 0.015)
  gain.gain.linearRampToValueAtTime(0, end)
  tone.connect(gain)
  gain.connect(context.destination)
  tone.start(start)
  tone.stop(end)
}

export function useTicketSound(result) {
  const audioRef = useRef(null)

  useEffect(() => () => {
    const audio = audioRef.current
    audioRef.current = null
    audio?.context.close().catch(() => {})
  }, [])

  useEffect(() => {
    const audio = audioRef.current
    if (!result || !audio) return

    let active = true
    audio.ready.then(() => {
      if (!active || audio.context.state !== 'running') return

      const { context } = audio
      const start = context.currentTime
      if (result.valid) {
        playTone(context, 'sine', 660, start, 0.10, 0.22)
        playTone(context, 'sine', 880, start + 0.11, 0.16, 0.22)
      } else {
        playTone(context, 'triangle', 180, start, 0.26, 0.24)
      }
    }).catch(() => {
      // Звук дополняет вердикт. Аудиоошибка не влияет на показ результата.
    })

    return () => { active = false }
  }, [result])

  // Вызывается при отправке формы, пока браузер обрабатывает действие пользователя.
  return function prepareSound() {
    try {
      const AudioContext = window.AudioContext ?? window.webkitAudioContext
      if (!AudioContext) return

      const context = audioRef.current?.context ?? new AudioContext()
      const ready = context.state === 'running'
        ? Promise.resolve()
        : context.resume().catch(() => {})
      audioRef.current = { context, ready }
    } catch {
      // Панель работает и без доступа к аудио.
    }
  }
}
