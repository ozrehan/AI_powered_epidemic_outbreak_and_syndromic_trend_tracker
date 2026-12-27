-- 002_legacy_cases_weekly.sql — Phase 1 data foundation
-- Migrates the OLD Day 3 table (cases_weekly, from build/database/)
-- into the new disease_reports table, if that old table exists.
-- If it does not exist, this migration is a no-op (except recording
-- its own version). Either way the database ends at the same schema
-- version — that is what the migration test checks.
--
-- The old table has no source, flag or test columns, so migrated rows
-- are marked: source 'epiclim-legacy', duplicate/outlier flags
-- recomputed by the loader afterwards (see db/load.py --reflag),
-- review_status 'ok', is_test FALSE. Migrated rows keep their old
-- data exactly; nothing is dropped or changed in value.

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables
               WHERE table_name = 'cases_weekly') THEN
        -- Register the legacy source once.
        INSERT INTO sources (name, kind, source_url, licence_note)
        SELECT 'epiclim_clean.csv (legacy cases_weekly)', 'epiclim',
               'https://doi.org/10.5281/zenodo.14580510',
               'EpiClim, Zenodo record 14580510. See LICENSES.md.'
        WHERE NOT EXISTS (SELECT 1 FROM sources WHERE name = 'epiclim_clean.csv (legacy cases_weekly)');

        -- Districts from the legacy table, unmatched to LGD (status
        -- 'unconfirmed'); the mapping file resolves them later.
        INSERT INTO districts (state_ut, district_original, latitude, longitude, mapping_status)
        SELECT DISTINCT state_ut, district, latitude, longitude, 'unconfirmed'
        FROM cases_weekly
        ON CONFLICT (state_ut, district_original) DO NOTHING;

        -- Reports. row_hash is computed the same way as the loader
        -- (db/load.py canonical_row_hash) so a later loader run of
        -- the same file recognises these rows as already present
        -- and never double-counts them. occurrence counts identical
        -- rows within the legacy table in file order (by id).
        INSERT INTO disease_reports (
            report_date, report_year, report_week, district_id, disease,
            cases, deaths, preci, lai, temp_k, is_test, source_id,
            duplicate_flag, outlier_flag, review_status, row_hash, occurrence
        )
        SELECT
            c.date, c.year, c.week, d.id, c.disease,
            c.cases, c.deaths, c.preci, c.lai, c.temp, FALSE,
            (SELECT id FROM sources WHERE name = 'epiclim_clean.csv (legacy cases_weekly)'),
            'none', FALSE, 'ok',
            encode(sha256(convert_to(
                c.date::text || '|' || c.state_ut || '|' || c.district || '|' ||
                c.disease || '|' || c.cases::text || '|' || COALESCE(c.deaths::text, '') || '|' ||
                COALESCE(c.preci::text, '') || '|' || COALESCE(c.lai::text, '') || '|' ||
                COALESCE(c.temp::text, '') || '|' ||
                COALESCE(c.latitude::text, '') || '|' || COALESCE(c.longitude::text, ''),
                'UTF8')), 'hex'),
            ROW_NUMBER() OVER (
                PARTITION BY c.date, c.state_ut, c.district, c.disease, c.cases,
                             c.deaths, c.preci, c.lai, c.temp, c.latitude, c.longitude
                ORDER BY c.id)
        FROM cases_weekly c
        JOIN districts d
          ON d.state_ut = c.state_ut AND d.district_original = c.district
        ON CONFLICT (row_hash, occurrence) DO NOTHING;
    END IF;
END $$;

INSERT INTO schema_migrations (version) VALUES ('002_legacy_cases_weekly')
ON CONFLICT (version) DO NOTHING;
