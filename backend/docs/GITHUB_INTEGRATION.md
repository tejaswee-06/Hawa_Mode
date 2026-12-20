# GitHub integration steps (nothing was pushed)

Repository: https://github.com/tejaswee-06/Hawa_Mode. It was cloned read-only on 2026-12-20: **empty, no commits, no branches**. There is no existing frontend or backend to preserve or overwrite.

Suggested steps, to run yourself after review:

```bat
git clone https://github.com/tejaswee-06/Hawa_Mode.git
cd Hawa_Mode
git checkout -b integration/backend
:: copy the CONTENTS of Hawa_Mode_Integrated_Backend\ into a backend folder, e.g.  Hawa_Mode\backend-service\
:: (or into the repo root if the frontend will live in Hawa_Mode\frontend\)
git add .
git status            :: confirm .env, .venv, data\raw, data\curated, *.sqlite3 are NOT listed (.gitignore)
git commit -m "Integrated Hawa Mode backend (Tejaswee + Rahul workstreams)"
git push -u origin integration/backend
:: open a pull request into main; Sohana adds frontend\ in a separate PR
```

- The generated real graph (`data/graph/graph.json`, tens of MB) is not ignored. Decide as a team whether to commit it or regenerate it per machine. `graph.graphml` is ignored by default.
- Never commit `.env` or any AWS credentials.
