# Northstar hosting options (reviewed 5 December 2026)

This note evaluates hosting for the existing architecture:

- Streamlit Community Cloud: current Python/Streamlit presentation layer.
- Django 5.2 + Django REST Framework: API and authentication.
- Neon PostgreSQL: managed database already prepared by the project owner.

The key requirement is a host that can run a Python/Django web service, make outbound TLS connections to Neon's PostgreSQL endpoint, store secrets privately, and do so without demanding a payment card. A free tier is not automatically suitable for real school records or production use.

## Short conclusion

**No provider in this review is confirmed as a dependable, no-card, production-suitable home for the Django API.** Do not enter payment details or create a paid trial just to test Northstar. Keep using local Django development with the existing Neon database while we continue building and testing.

## Provider comparison

| Provider | Django fit | Neon PostgreSQL | Card / account barrier | Assessment |
|---|---|---|---|---|
| Render Free | Native Python web service; the repository already has an optional Blueprint | Technically compatible through private environment variables and outbound TLS | The user's actual signup flow requests card verification; Render's terms allow a temporary authorization up to USD 1 | Not usable for this project right now because no card is available. |
| Vercel Hobby | Official zero-configuration Django support added in April 2026 | Django can use Neon's pooled PostgreSQL URL as a runtime environment variable; migrations need a separate controlled step | The public docs reviewed do not promise card-free signup. Terms require account holders to be at least 16. Hobby is for personal or non-commercial use only. | Possible prototype candidate only if account eligibility and signup requirements are satisfied. Not a production host for an institution. Never put real student records on a personal demo. |
| Northflank Sandbox | Supports services and custom workloads | A Django service can use an external database URL | Official pricing says a valid payment method is required | Exclude while card-free hosting is mandatory. |
| Koyeb Free | Supports Python web services | External PostgreSQL can be used by an app, subject to platform networking | Koyeb says a credit card is required and documents a USD 29 pre-authorisation | Exclude. |
| Fly.io Free | Runs containerised Django apps | External Neon is technically possible | Current pricing says a credit card is required | Exclude. |
| PythonAnywhere Beginner | Can host a small Django web app | Free accounts have restricted outbound internet; PythonAnywhere says external databases require a paid plan. Its built-in PostgreSQL is also paid-only. | Free account exists, but it does not meet the Neon requirement | Not a match for the current architecture. |
| Hugging Face Spaces | Docker can run web apps, but it is designed for demos | Network access is limited to standard web ports; Neon PostgreSQL requires database connectivity | Current docs say Docker/Gradio compute Spaces require a paid subscription, even though CPU Basic has no hourly compute price | Not a free no-card Django host. |

## Official references

- Render card verification and free service information: https://render.com/terms and https://render.com/docs/free
- Vercel Django support: https://vercel.com/changelog/zero-configuration-django-support
- Vercel Hobby plan: https://vercel.com/docs/plans/hobby
- Vercel terms (minimum age and Hobby restrictions): https://vercel.com/legal/terms
- Northflank pricing: https://northflank.com/pricing
- Koyeb pricing FAQ: https://www.koyeb.com/docs/faqs/pricing
- Fly.io pricing: https://fly.io/pricing/
- PythonAnywhere pricing: https://www.pythonanywhere.com/pricing/
- PythonAnywhere free-account limits: https://help.pythonanywhere.com/pages/FreeAccountsFeatures
- PythonAnywhere database availability: https://help.pythonanywhere.com/pages/KindsOfDatabases/
- Hugging Face Spaces overview: https://huggingface.co/docs/hub/spaces-overview

## Safe deployment plan

1. Keep the existing Neon database. Do not rotate, paste, or commit its connection strings unless there is evidence they were exposed.
2. Continue local Django development with SQLite for tests and the private Neon URL for an intentional integration test.
3. Keep Streamlit Community Cloud as the public product preview; it must contain fictional sample data only.
4. Revisit Vercel only for a personal, non-commercial prototype if the account holder meets its age terms and the signup flow does not request a payment method. Vercel Hobby is not approved here for actual school/academy operations or personal student data.
5. Revisit a conventional Django host when a genuinely card-free plan is verified, or when an adult/institution can approve a properly budgeted paid service. Never bypass billing, age, or identity checks.

## Neon connection pattern

- Runtime: DATABASE_URL = Neon pooled connection string (the -pooler hostname).
- Migrations: DATABASE_URL_UNPOOLED = Neon direct connection string.
- Both values belong only in the API host's private environment-variable settings. Never put either in frontend code, a public repository, screenshots, or chat.
