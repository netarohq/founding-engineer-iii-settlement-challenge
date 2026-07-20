# Netaro Founding Engineer III — Atomic Settlement Interview

This repository is the starter project for Netaro's 55-minute recorded systems challenge.

The task is not to build a product from scratch. You will repair and defend the core execution loop of a high-value settlement service under concurrency, duplicate requests, ambiguous payout outcomes, and worker crashes.

## Before you begin

1. Start an unedited full-screen recording before reading `CHALLENGE.md` or inspecting the code.
2. You have 55 minutes maximum.
3. AI tools and official documentation are allowed and encouraged.
4. Your final action must be a Git commit. Show its hash on screen before stopping the recording.
5. Netaro evaluates exactly that recorded commit. Later commits are ignored.

Read [CHALLENGE.md](CHALLENGE.md) after recording starts.

## Environment check

Requirements:

- Docker with Docker Compose v2
- Git
- Ports 8000 and 5432 available, or overrides via `API_HOST_PORT` and `POSTGRES_HOST_PORT`

Start the stack:

```bash
docker compose up --build
```

In another terminal:

```bash
curl --fail http://localhost:8000/health
```

Run the focused suite:

```bash
docker compose run --rm test
```

The starter intentionally contains failing correctness tests. Environment or dependency failures are not part of the challenge.

## Submission

Complete [SUBMISSION.md](SUBMISSION.md), commit all work, show the commit hash in the recording, and submit:

- repository URL or archive;
- final commit hash;
- recording URL;
- completed `SUBMISSION.md`.

Keep your solution private. Do not publish a fork, open a pull request against this
repository, or post implementation details in a public issue. Submit a private
repository that grants the interview team access, or send an archive through the
channel Netaro provides.

If you run out of time, stop. Clearly describe what remains unsafe.
