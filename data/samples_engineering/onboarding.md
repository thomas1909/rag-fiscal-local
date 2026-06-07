# Engineering Onboarding Guide

Welcome to the Platform team. This guide gets a new engineer from a fresh laptop
to a running local stack and a first merged change. Read it end to end before
asking in the team channel — most first-week questions are answered here.

## Accounts and Access

On your first day, request access to the internal GitLab, the artifact registry,
and the staging Kubernetes cluster through the access portal. Approvals are
handled by your onboarding buddy and usually clear within a few hours. You will
not be able to deploy to staging until your cluster role binding is active, so
request it early. Production access is granted only after you have shipped at
least three changes to staging and completed the security training module.

## Local Development Environment

We standardize on a containerized dev environment to avoid "works on my machine"
problems. Install the container runtime, clone the platform monorepo, and run the
bootstrap script in the repository root. The bootstrap script provisions a local
database, seeds it with anonymized sample data, and starts the service mesh. The
first run downloads several gigabytes of base images and can take twenty minutes;
subsequent runs use the local cache and start in under a minute.

If the bootstrap script fails on the database migration step, the most common
cause is a stale volume from a previous install. Remove the named volume and
re-run the script. If the service mesh fails to start, check that no other
process is bound to the mesh admin port, which the script expects to be free.

## Making Your First Change

Pick a starter issue labeled "good first issue" from the team board. Create a
branch off main, make your change, and open a merge request. Every merge request
must pass the linter, the unit test suite, and at least one human review before
it can be merged. The continuous integration pipeline runs automatically on every
push and posts its status back to the merge request.

Keep your first change small — a documentation fix or a single bug fix is ideal.
Large refactors are hard to review and are better tackled once you understand the
codebase. Your onboarding buddy will be assigned as the default reviewer for your
first week.

## Getting Help

The team channel is the right place for most questions. For anything urgent that
blocks your work, mention your onboarding buddy directly. We hold a daily standup
at ten in the morning and a weekly architecture review on Thursday afternoons.
