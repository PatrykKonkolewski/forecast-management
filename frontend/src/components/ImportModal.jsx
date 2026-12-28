import { useState } from 'react'
import { forecastApi } from '../utils/api'

export default function ImportModal({ users = [], onClose, onImported }) {
  const [file, setFile] = useState(null)
  const [userId, setUserId] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState(null)

  const check = async (f, uid) => {
    setPreview(null)
    setError('')
    if (!f) return
    setBusy(true)
    try {
      const { data } = await forecastApi.importXlsx(f, true, uid)
      setPreview(data)
    } catch (err) {
      const d = err.response?.data?.detail
      setError((typeof d === 'string' ? d : JSON.stringify(d)) || `Nie udało się sprawdzić pliku. (${err.message})`)
    } finally {
      setBusy(false)
    }
  }

  const onFile = (e) => {
    const f = e.target.files?.[0] || null
    setFile(f)
    setDone(null)
    check(f, userId)
  }

  const onUser = (e) => {
    setUserId(e.target.value)
    check(file, e.target.value)
  }

  const doImport = async () => {
    setBusy(true)
    setError('')
    try {
      const { data } = await forecastApi.importXlsx(file, false, userId)
      if (data.imported) {
        setDone(data)
        setPreview(null)
        onImported?.()
      } else {
        setPreview(data)
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Import nie powiódł się.')
    } finally {
      setBusy(false)
    }
  }

  const total = preview ? preview.forecasts_new + preview.recurring_new : 0
  const canImport = preview && preview.ok && total > 0 && !busy

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div className="relative card w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold text-slate-800 mb-1">Import forecastów z Excela</h2>
        <p className="text-slate-500 text-sm mb-4">
          Użyj szablonu Forecast_szablon.xlsx. Najpierw sprawdzimy plik, nic nie zostanie zapisane, dopóki nie klikniesz „Importuj".
        </p>

        {done ? (
          <div className="bg-green-50 border border-green-200 text-green-800 text-sm px-3 py-3 rounded-lg mb-4">
            Zaimportowano dla: <b>{done.owner}</b>. Forecasty zwykłe: {done.forecasts_new}, rekurencyjne: {done.recurring_new} ({done.recurring_quarters} kwartałów).
            {done.duplicates.length > 0 && <> Pominięte duplikaty: {done.duplicates.length}.</>}
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <label className="label">Plik .xlsx</label>
              <input className="input" type="file" accept=".xlsx" onChange={onFile} />
            </div>
            <div>
              <label className="label">Handlowiec</label>
              <select className="input" value={userId} onChange={onUser}>
                <option value="">Z pliku (pole „Handlowiec" w arkuszu Forecasty)</option>
                {users.filter(u => u.is_active !== false).map(u => (
                  <option key={u.id} value={u.id}>{u.full_name}</option>
                ))}
              </select>
            </div>

            {busy && <p className="text-slate-500 text-sm">Sprawdzanie...</p>}

            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-3 py-2 rounded-lg">{error}</div>
            )}

            {preview && (
              <div className="text-sm space-y-2">
                <div className="bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-slate-700">
                  <div>Handlowiec: <b>{preview.owner || '—'}</b></div>
                  <div>Nowe forecasty zwykłe: <b>{preview.forecasts_new}</b></div>
                  <div>Nowe rekurencyjne: <b>{preview.recurring_new}</b> ({preview.recurring_quarters} kwartałów)</div>
                  {preview.duplicates.length > 0 && (
                    <div className="text-amber-700">
                      Duplikaty (zostaną pominięte): <b>{preview.duplicates.length}</b>
                    </div>
                  )}
                </div>
                {preview.errors.length > 0 && (
                  <div className="bg-red-50 border border-red-200 text-red-700 rounded-lg px-3 py-2">
                    <p className="font-medium mb-1">Popraw plik i wybierz go ponownie. Nic nie zostało zapisane:</p>
                    <ul className="list-disc pl-5 space-y-0.5">
                      {preview.errors.slice(0, 30).map((e, i) => (
                        <li key={i}>{e.sheet}, wiersz {e.row}: {e.message}</li>
                      ))}
                    </ul>
                    {preview.errors.length > 30 && <p className="mt-1">…i {preview.errors.length - 30} kolejnych.</p>}
                  </div>
                )}
                {preview.ok && total === 0 && (
                  <p className="text-slate-500">Brak nowych wierszy do zaimportowania.</p>
                )}
              </div>
            )}
          </div>
        )}

        <div className="flex gap-3 mt-6">
          <button onClick={onClose} className="btn-ghost flex-1">{done ? 'Zamknij' : 'Anuluj'}</button>
          {!done && (
            <button onClick={doImport} className="btn-primary flex-1 py-2" disabled={!canImport}>
              Importuj
            </button>
          )}
        </div>
      </div>
    </div>
  )
}