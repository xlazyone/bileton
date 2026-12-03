import { useEffect, useRef } from 'react'
import { readQrFrame } from '../utils/qrReader'

export default function QrCamera({ onRead, onError }) {
  const videoRef = useRef(null)

  useEffect(() => {
    const video = videoRef.current
    const canvas = document.createElement('canvas')
    let active = true
    let stream
    let timer

    function stop() {
      active = false
      clearTimeout(timer)
      stream?.getTracks().forEach((track) => track.stop())
      video.srcObject = null
    }

    function scan() {
      if (!active) return
      if (video.readyState >= 2 && video.videoWidth && video.videoHeight) {
        try {
          const token = readQrFrame(video, video.videoWidth, video.videoHeight, canvas)
          if (token) {
            stop()
            onRead(token)
            return
          }
        } catch {
          stop()
          onError('Не удалось прочитать изображение с камеры.')
          return
        }
      }
      timer = setTimeout(scan, 160)
    }

    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' } },
          audio: false,
        })
        if (!active) {
          stop()
          return
        }
        video.srcObject = stream
        await video.play()
        scan()
      } catch {
        if (!active) return
        stop()
        onError('Не удалось включить камеру. Проверьте разрешение или выберите файл с QR.')
      }
    }

    start()
    return stop
  }, [onRead, onError])

  return <video ref={videoRef} className="controller-camera" aria-label="Камера для чтения QR" muted playsInline />
}
