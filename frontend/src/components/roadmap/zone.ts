import { Check, Clock, TriangleAlert } from 'lucide-react'

/** Zona di un esame: colore e icona insieme, mai solo colore. */
export const ZONE = {
  ok: { variant: 'success', icon: Check },
  tight: { variant: 'warning', icon: Clock },
  risk: { variant: 'destructive', icon: TriangleAlert },
} as const

/** Evento: la tabella di marcia è cambiata (decisione applicata): chi la mostra si ricarica. */
export const ROADMAP_CHANGED = 'studyos:roadmap'
