# Changelog

[Português](CHANGELOG.pt.md)

## 1.8.0 — 2026-12-10

Downloads: Android 1.59 · Desktop 0.3.5 (Windows/Linux) · Extension 0.13.1 — [release v1.8.0](https://github.com/Canoruss/odysseus-kit/releases/tag/v1.8.0)

- **Android 1.59**: app logic (voice, alerts, agent, safety policy and session guard) moved to Rust, faster and more stable.
- **Desktop 0.3.5** and **Extension 0.13.1** are included again in this release, so all downloads are in one place.
- New **Diary** tab: encrypted entries, export/import, delete entry, save confirmation.
- New **Tidy email** tab: suggests archiving newsletters and promos, with category chips and search. It never deletes.
- **Health** and **Writing** tabs are now grouped.
- **Finance** page redesigned: month navigation, budgets, forecast, fixed expenses, debt progress, CSV export and PDF receipts.
- **Bills**: undated bills list, amounts like "1.234,50", 30-day total, calendar (.ics) and next date for recurring bills. Paying or removing a bill also deletes its debt.
- **Glucose**: editable diabetes scheme card, Log/History/Analysis tabs, 7-day view, below-70 episodes, "repeat last dose", reading age, post-workout log, correlations, diet tips and CSV export. Glucose data is owner-only.
- **Cycle**: printable report for the doctor, pre-period symptom pattern, ICS in English and better contrast.
- **Focus**: 2-minute starter, 7-day chart and task suggestion. Sessions that finish while the page is closed still count.
- **Free games**: "ending soon" filter and a "no longer free" marker on saved games. Saving returns you to the same filter.
- **Compose**: Telegram, X, Threads, Instagram, Reddit and Discord formats, saved draft and dictation.
- **Ideas inbox**: priorities, edit title, search and "copy list".
- **Routine/Study**: habits with streaks and a 12-week heatmap, edit task, clock-based pomodoro and "next steps".
- **Status**: summary banner, service checks with response time, container health and uptime.
- **Dreams**: longer readings in the dream's language and lucid/recurring tags. **Quiet hours**: status is shown, and start and end can't be the same.
- Fixes: a fresh install no longer crashes without `debts.json`, and hub data is stored in the configured `hub_dir`. Status probes come from config, and over 600 new English translations were added.

## 1.7.1 — 2026-11-27
- Source for Android 1.58, Desktop 0.3.5 and Extension 0.13.1 in the repository.
- Status tab: RAM/swap as used/total and CPU line. New README with downloads table and screenshots.

## 1.7.0 — 2026-11-27
- New floating **Status** tab: model usage for everyone; server disk/RAM/containers for the owner.

## 1.6.0 — 2026-11-24
- New **Optimise media** tab: shrink videos and images, optional AI upscaling (Real-ESRGAN, CPU).

## Earlier
- 1.5.0 (2026-11-24): browser extension, guide, search, quiet hours, games per store.
- 1.1.0 (2026-11-15): Prompts, usage bar, choice buttons, reminders for all users.
- 1.0.0 (2026-11-14): first public release.
