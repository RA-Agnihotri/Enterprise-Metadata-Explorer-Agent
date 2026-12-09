# Enterprise Data Intelligence Portal (EDIP) — Snowflake POC

Streamlit-in-Snowflake portal built from the reference screens in `GCCT Data Model/Dashboard Image/`
and `enterprise_data_intelligence_portal_build_prompt (1).md`, with the GCCT layer flow
`STAGE → CORE → SBSL → GCCT_STAGE → GCCT_TRANS → GCCT_WORK → GCCT_TARGET → GCCT_VIEWS → GCCT_EXPORT_VIEWS`.

Pages: Overview · Data Model Explorer (+ Table Details / attribute drawer) · Lineage Explorer · Governed Data Analyst ·
Metadata Sources & Definition Sync · Governance & Access Controls · Platform Administration.

## What is real vs SAMPLE vs unconfigured

| Area | Status in this POC |
|---|---|
| KPIs, layer counts, objects, columns, PK/FK, tags, policies | **Real** – discovered from `INFORMATION_SCHEMA`, `SHOW … KEYS`, `POLICY_REFERENCES`, `TAG_REFERENCES` |
| Lineage (table + column, depth 1–5) | **Real** – `SNOWFLAKE.CORE.GET_LINEAGE`, no parser, no AI edges |
| Data estate `EDIP_POC_DB` (9 layer schemas, 23 tables/views, 7 procedures) | **SAMPLE** data, labelled in comments and in the UI |
| Excel/CSV + Erwin + Snowflake-comment definition sync | **Real** pipeline, reading SAMPLE files in `data/` |
| 19 approved definitions | Created by `sql/08_sample_review_actions.sql` through the audited steward procedure (POC only) |
| Confluence / Internal website connectors | **Not configured** – boundary in `sql/07_optional_external_connectors.sql` |
| Data Analyst | Governed SQL against `GCCT_VIEWS.SV_CAPITAL_REPORTING`. Cortex Analyst is used when Cortex is available; on this trial account the deterministic semantic resolver runs instead (stated in the UI) |
| Notifications | Disabled – needs a notification integration |
| Scheduled jobs | Real Snowflake tasks, created **suspended** (resume in Admin) |

## Project layout

```
edip_portal/
  streamlit_app.py            entry point (router + shell)
  snowflake.yml               Workspace app definition (artifacts list)
  pyproject.toml              default Workspace dependencies (no extra packages)
  .streamlit/config.toml      theme
  edip/config/settings.py     repository location + navigation
  edip/services/              SQL lives here only (bound parameters, role-aware cache)
    snowflake_session.py  metadata_service.py  lineage_service.py  definition_service.py
    analyst_service.py    governance_service.py admin_service.py
  edip/components/            theme, icons, shell (header/sidebar), CCv2 components:
    rich_table.py (interactive table)  card_list.py (clickable cards)  lineage_graph.py (graph)
  edip/views/                 one module per page
  procs/                      Python stored-procedure handlers (uploaded to @EDIP_META.EDIP_CODE)
    metadata_discovery.py  definition_matching.py  definition_sync.py  external_connectors.py
  sql/
    01_create_sample_estate.sql        SAMPLE 9-layer estate (skip in real environments)
    02_load_sample_pipeline.sql        SAMPLE data, layer procedures (native lineage), views, semantic view
    03_create_metadata_repository.sql  EDIP_META repository tables + stages
    04_create_metadata_procedures.sql  views, discovery/sync/review procedures, tasks
    05_create_roles_policies_grants.sql EDIP_* roles, SENSITIVITY tag, masking + row access policies, grants
    06_seed_configuration.sql          application, layers, subject areas, sources, permissions, settings
    07_optional_external_connectors.sql Confluence / website (placeholders – not run by default)
    08_sample_review_actions.sql       POC-only bootstrap approvals (do not run in production)
  data/excel, data/erwin      SAMPLE definition files
  tests/                      unit tests (no Snowflake needed)
```

## Deploy to another environment

Prerequisites: a role that can create databases, roles and policies (ACCOUNTADMIN in the POC), a warehouse,
a compute pool for Workspace Streamlit, and Enterprise Edition (row access / masking policies, `GET_LINEAGE`).

1. **Search & replace names if needed.** Defaults: database `EDIP_POC_DB`, warehouse `COMPUTE_WH`.
   Change them in `sql/*.sql`, `procs/*.py` (`REPO = ...`) and `edip/config/settings.py`
   (or set env vars `EDIP_REPO_DATABASE` / `EDIP_REPO_SCHEMA`).
2. **Run the SQL** (Snowsight worksheet or `snow sql -f`), in order:
   ```bash
   snow sql -f sql/01_create_sample_estate.sql        # SAMPLE only
   snow sql -f sql/02_load_sample_pipeline.sql        # SAMPLE only
   snow sql -f sql/03_create_metadata_repository.sql
   snow stage copy procs/metadata_discovery.py  @EDIP_POC_DB.EDIP_META.EDIP_CODE --overwrite
   snow stage copy procs/definition_matching.py @EDIP_POC_DB.EDIP_META.EDIP_CODE --overwrite
   snow stage copy procs/definition_sync.py     @EDIP_POC_DB.EDIP_META.EDIP_CODE --overwrite
   snow sql -f sql/04_create_metadata_procedures.sql
   snow sql -f sql/05_create_roles_policies_grants.sql
   snow sql -f sql/06_seed_configuration.sql
   snow stage copy data/excel/SAMPLE_capital_glossary.csv      @EDIP_POC_DB.EDIP_META.DEFINITION_FILES/excel --overwrite
   snow stage copy data/erwin/SAMPLE_erwin_data_dictionary.csv @EDIP_POC_DB.EDIP_META.DEFINITION_FILES/erwin --overwrite
   ```
   PUT/`stage copy` must use `AUTO_COMPRESS=FALSE` (the default for `snow stage copy` of .py/.csv).
3. **Populate the repository**
   ```sql
   CALL EDIP_POC_DB.EDIP_META.SP_DISCOVER_METADATA('CAPITAL_REPORTING', TRUE);
   CALL EDIP_POC_DB.EDIP_META.SP_APPLY_CURATED_SAMPLE();          -- SAMPLE curated attributes
   CALL EDIP_POC_DB.EDIP_META.SP_SYNC_DEFINITIONS('EXCEL');
   CALL EDIP_POC_DB.EDIP_META.SP_SYNC_DEFINITIONS('ERWIN');
   CALL EDIP_POC_DB.EDIP_META.SP_SYNC_DEFINITIONS('SNOWFLAKE');
   -- POC demo only: sql/08_sample_review_actions.sql
   ```
   Native lineage for newly created objects can take a few minutes to appear; re-run discovery afterwards.
4. **Deploy the app.** In Workspaces open `streamlit_app.py` and click **Run** (uses `snowflake.yml`:
   `COMPUTE_WH`, `SYSTEM_COMPUTE_POOL_CPU`), then publish; or `snow streamlit deploy` from this folder.
   Grant the published app to the `EDIP_*` roles that should use it.
5. **Schedule** (optional): Admin → Applications → *Resume schedule*, or
   `ALTER TASK ... T_EDIP_DEFINITION_SYNC_EXCEL RESUME; ... ERWIN RESUME; ... T_EDIP_METADATA_DISCOVERY RESUME;`

## Onboard a real application (no SAMPLE data)

Skip scripts 01, 02 and 08. Insert one `APPLICATION_MASTER` row (database), one `DATA_LAYER_CONFIG` row per layer schema
(order + colour), subject areas and `SUBJECT_AREA_OBJECT_MAP` rows (an object may map to several subject areas),
point `APP_SETTING.SEMANTIC_VIEW` at your governed semantic view, then run discovery. Discovery never overwrites
curated fields (business description, steward, criticality) and soft-deletes objects that disappear.

## Security model

* Snowflake is the security boundary: RBAC, `GOVERNANCE.RAP_REGION` (row access via `ROLE_REGION_ACCESS`) and
  `GOVERNANCE.MP_MASK_PII` (masking). The portal UI only reflects them.
* Steward actions go through `SP_REVIEW_DEFINITION` (**EXECUTE AS CALLER**, checks `IS_ROLE_IN_SESSION`), are written
  to `DEFINITION_APPROVAL`, and never overwrite an approved definition without a new version (`COLUMN_DEFINITION_HISTORY`).
* Analyst questions run through a caller's-rights connection when the runtime provides one, otherwise under the app
  owner's role (shown as "Execution" in the Sources tab). For per-viewer enforcement, publish the app with
  caller's-rights enabled and grant `SELECT` on the semantic view to the analyst roles.
* All SQL values are bound; identifiers are validated (`snowflake_session.ident/fqn`) or come from allow-lists.
  Cell text is HTML-escaped. No credentials are stored in code, tables or logs (connectors store secret *names* only).
* Audit: `METADATA_AUDIT`, `LINEAGE_AUDIT`, `ANALYST_QUERY_AUDIT` (question, SQL hash, query id – no result values),
  `ADMIN_ACTION_AUDIT`; unified in `V_AUDIT_EVENTS`.

## Tests

```bash
pip install pytest pandas "streamlit>=1.54"
python -m pytest tests -q        # 29 tests: matching, parsing, analyst planner/SQL, lineage parsing, identifier safety
```

## Remaining prerequisites / known limits

* **Confluence / internal website:** service account, token, host allow-list → run `sql/07_…` with real values.
* **Cortex Analyst:** unavailable on trial accounts; the resolver covers capital, RWA, EAD, exposure count and capital
  ratio by region / entity / sector / quarter. Enable Cortex to extend to free-form questions.
* **Usage tab:** needs `SNOWFLAKE.ACCOUNT_USAGE.ACCESS_HISTORY` (Enterprise Edition, up to 3 h latency).
* **KPI trends:** shown only once `METRIC_SNAPSHOT` has snapshots at least one day apart (daily discovery task).
* `GET_LINEAGE` column domain takes `DB.SCHEMA.TABLE.COLUMN` as the object name (validated in this account);
  results beyond distance 5 are not available from Snowflake.
