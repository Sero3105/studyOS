import { useState } from 'react'
import { ListPlus } from 'lucide-react'
import Modal from '../ui/Modal'
import { Button } from '../ui/button'
import { Field, FieldDescription, FieldLabel } from '../ui/field'
import { Spinner } from '../ui/spinner'
import { Textarea } from '../ui/textarea'
import { importTopics } from '../../services/subjectService'
import type { Topic } from '../../services/subjectService'
import { errorMessage } from '../../utils/errors'
import { ApiError } from '../../services/apiClient'
import { useLanguage } from '../../i18n/useLanguage'

/** "Incolla l'indice": una riga per argomento, con pagine o quantità; diventano argomenti in coda, nell'ordine delle righe. */
function IndexImport({ subjectId, onImported }: { subjectId: number; onImported: (topics: Topic[]) => void }) {
  const { t } = useLanguage()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    setBusy(true); setError('')
    try { onImported(await importTopics(subjectId, text)); setText(''); setOpen(false) }
    catch (e) { setError(e instanceof ApiError && e.status === 422 ? t('roadmap.import.error') : errorMessage(e, t('roadmap.import.error'))) }
    finally { setBusy(false) }
  }

  return (
    <>
      <Button type="button" variant="outline" onClick={() => setOpen(true)}><ListPlus data-icon="inline-start" aria-hidden="true" />{t('roadmap.import.open')}</Button>
      {open && (
        <Modal title={t('roadmap.import.title')} description={t('roadmap.import.description')} onClose={() => setOpen(false)}>
          <div className="flex flex-col gap-4">
            <Field>
              <FieldLabel htmlFor={`index-${subjectId}`}>{t('roadmap.import.label')}</FieldLabel>
              <Textarea id={`index-${subjectId}`} className="font-mono text-sm" rows={10} maxLength={20000} value={text} onChange={(e) => setText(e.target.value)}
                placeholder={t('roadmap.import.placeholder')} autoFocus />
              <FieldDescription>{t('roadmap.import.hint')}</FieldDescription>
            </Field>
            {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setOpen(false)}>{t('common.cancel')}</Button>
              <Button disabled={busy || !text.trim()} onClick={() => void submit()}>{busy && <Spinner data-icon="inline-start" />}{t('roadmap.import.submit')}</Button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}

export default IndexImport
