# Frontend UI

The student dashboard is implemented in `frontend/app/page.tsx` using the Next.js App Router, React state, TypeScript, and Tailwind CSS.

## Student inputs
- Topic name (2–240 characters)
- Class/education level
- Subject (options adapt to the selected level)
- Explanation language: Hindi + Hinglish, simple Hindi, or Hinglish
- Video duration (3–5 minutes by default, with longer choices)

## Result areas
- Generation progress stages: research, script, fact-check, voice/visuals, render
- Video-player placeholder
- Short-notes placeholder
- Exactly three revision-question examples
- Sources and references placeholder

## Current integration boundary
This branch implements the frontend experience only. The progress indicator is a clearly labelled local UI demo; it does not enqueue a backend job or produce a video. The player, notes, topic-specific questions, and source links remain empty states until the generation API and media pipeline are integrated. Do not present demo progress as real processing.

## Run
From `frontend/`, run `npm install` and `npm run dev`. The frontend expects the API base URL to be configured in the root `.env` when backend calls are added.
