# On-Call Quick Notes

A short reference card for the on-call rotation. Keep it open during your shift.

## Rolling Back

If a production deploy causes errors, roll back immediately rather than trying to
fix forward under pressure. The pipeline keeps the previous three images, so a
rollback is a single click that redeploys the last known-good image. Rolling back
takes about two minutes. Once the rollback is healthy, open an incident ticket and
investigate the root cause before attempting the deploy again.

## Paging Etiquette

Acknowledge a page within fifteen minutes even if you cannot fix it immediately,
so the system knows a human is engaged. Escalate to the secondary on-call if you
have not made progress within thirty minutes.
