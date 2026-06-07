# Deployment Runbook

This runbook describes how the platform services are deployed to staging and
production, and what to do when a deployment goes wrong.

## Deployment Pipeline

Deployments are driven entirely by the continuous integration pipeline. When a
merge request is merged to main, the pipeline builds a container image, tags it
with the commit SHA, pushes it to the artifact registry, and triggers a rollout
to staging. The rollout uses a rolling update strategy: new pods are brought up
and health-checked before old pods are terminated, so there is no downtime during
a normal deploy.

Promotion to production is a manual gate. After staging has been healthy for at
least thirty minutes, an engineer with production access clicks the promote
button in the pipeline. The same image that was validated in staging is promoted;
we never rebuild between environments, which guarantees that what was tested is
exactly what ships.

## Health Checks and Retries

Every service exposes a readiness probe and a liveness probe. The readiness probe
gates traffic: a pod receives requests only after it reports ready. The liveness
probe restarts a pod that has become unresponsive. The deployment service retries
failed rollout steps three times with exponential backoff before it marks the
rollout as failed and pages the on-call engineer.

## Rolling Back

If a production deploy causes errors, roll back immediately rather than trying to
fix forward under pressure. The pipeline keeps the previous three images, so a
rollback is a single click that redeploys the last known-good image. Rolling back
takes about two minutes. Once the rollback is healthy, open an incident ticket and
investigate the root cause before attempting the deploy again.

## On-Call Responsibilities

The on-call engineer watches the alerting dashboard and responds to pages within
fifteen minutes. Most pages are deployment-related and resolved by a rollback.
Document every incident in the incident log, even minor ones, so the team can spot
recurring patterns during the weekly review.
