# KenzoAI — TODO

## Investment Agent
- [ ] Replace mock portfolio with CSV import (`~/Documents/KenzoAI/portfolio/positions.csv`)
- [ ] Optional: add UI uploader + live price fetch + gain/loss
- [ ] Allocation chart and alert rules

## LinkedIn Agent
- [x] Robust `/linkedin/generate` (no empty results)
- [x] UI rerun after generation
- [ ] V2: prompt presets, hashtag sets, image prompts, auto-schedule

## RAG / Docs
- [ ] Upload progress toasts; error badges per file
- [ ] Show source chips in answers

## Cars Agent
- [ ] Scheduled daily refresh (8am) with unread badge
- [ ] Weekly digest export to Markdown

## Chat / Memory
- [ ] Per-agent memory summaries; long-term profile notes UI
- [ ] Token and latency metrics in Monitor tab

## Infra
- [ ] One-click clean restart script (stop + start + health check)
- [ ] Rotate backups of `kenzo.db` (keep last 5)