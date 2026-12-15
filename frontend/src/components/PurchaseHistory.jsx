import { useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchMyTickets, fetchTicketQr } from '../api/tickets'
import { useAsync } from '../hooks/useAsync'
import { formatDateTime } from '../utils/schedule'
import { EmptyState, ErrorState, LoadingState } from './PageState'

const STATUS_LABELS = {
  paid: 'Оплачен',
  used: 'Проход подтверждён',
  expired: 'Срок истёк',
}

function TicketQr({ ticket }) {
  const qr = useAsync(() => fetchTicketQr(ticket.id), ticket.id)
  if (qr.status === 'loading') return <LoadingState text="Загружаем QR…" />
  if (qr.status === 'error') {
    return <ErrorState error={qr.error} onRetry={qr.retry} title="Не удалось открыть QR" />
  }
  return (
    <div className="ticket-card history-ticket__qr">
      <img src={qr.data} alt={`QR-билет: ${ticket.movie_title}, ${ticket.seat}`} />
      <a className="button button--ghost" href={qr.data} download={`bileton-${ticket.id}.png`}>
        Скачать QR
      </a>
    </div>
  )
}

export default function PurchaseHistory({ userId }) {
  const history = useAsync(fetchMyTickets, userId)
  const [view, setView] = useState('purchases')
  const [openQr, setOpenQr] = useState(null)

  function changeView(nextView) {
    setView(nextView)
    setOpenQr(null)
  }

  const tickets = history.data ?? []
  const visits = tickets.filter((ticket) => ticket.status === 'used')
  visits.sort((first, second) => (Date.parse(second.used_at) || 0) - (Date.parse(first.used_at) || 0))
  const showVisits = view === 'visits'
  const visibleTickets = showVisits ? visits : tickets

  return (
    <section className="purchase-history" aria-labelledby="purchase-history-title">
      <div className="purchase-history__header">
        <h2 id="purchase-history-title">Мои билеты</h2>
        {history.status === 'success' && (
          <button type="button" className="button button--ghost" onClick={() => {
            setOpenQr(null)
            history.retry()
          }}>
            Обновить историю
          </button>
        )}
      </div>
      <div className="purchase-history__views" role="group" aria-label="Раздел истории">
        <button type="button" aria-pressed={!showVisits} onClick={() => changeView('purchases')}>
          Покупки
        </button>
        <button type="button" aria-pressed={showVisits} onClick={() => changeView('visits')}>
          Просмотры
        </button>
      </div>

      {history.status === 'loading' && <LoadingState text="Загружаем билеты…" />}
      {history.status === 'error' && (
        <ErrorState error={history.error} onRetry={history.retry} title="Не удалось загрузить билеты" />
      )}
      {history.status === 'success' && visibleTickets.length === 0 && (
        <EmptyState
          title={showVisits ? 'Проходов пока нет' : 'Покупок пока нет'}
          text={showVisits ? 'Здесь появятся билеты после проверки QR на входе.' : null}
        >
          {!showVisits && <Link to="/" className="button button--ghost">К афише</Link>}
        </EmptyState>
      )}
      {visibleTickets.length > 0 && (
        <ul className="purchase-history__list">
          {visibleTickets.map((ticket) => (
            <li key={ticket.id} className="history-ticket">
              <div className="history-ticket__header">
                <div>
                  <h3>{ticket.movie_title}</h3>
                  <p>{formatDateTime(new Date(ticket.starts_at))} · {ticket.hall_name}</p>
                  <p>{ticket.seat}</p>
                </div>
                <span className={`history-ticket__status history-ticket__status--${ticket.status}`}>
                  {STATUS_LABELS[ticket.status]}
                </span>
              </div>
              <div className="history-ticket__footer">
                <dl>
                  {ticket.paid_at && (
                    <div><dt>Оплата</dt><dd>{formatDateTime(new Date(ticket.paid_at))}</dd></div>
                  )}
                  {ticket.used_at && (
                    <div><dt>Проход по QR</dt><dd>{formatDateTime(new Date(ticket.used_at))}</dd></div>
                  )}
                </dl>
                {ticket.qr_available && (
                  <button
                    type="button"
                    className="button button--primary"
                    aria-expanded={openQr === ticket.id}
                    onClick={() => setOpenQr(openQr === ticket.id ? null : ticket.id)}
                  >
                    {openQr === ticket.id ? 'Скрыть QR' : 'Показать QR'}
                  </button>
                )}
              </div>
              {openQr === ticket.id && ticket.qr_available && <TicketQr key={ticket.id} ticket={ticket} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
