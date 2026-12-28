/*
# POS Sinar Logam — Skema Sinkronisasi Cloud Multi-Device

1. Ringkasan
   Membuat basis data cloud untuk sinkronisasi multi-device aplikasi POS Sinar Logam:
   tabel penyimpanan + fungsi merge/checkout atomik yang dipanggil aplikasi.

2. Tabel Baru
   - `kasir_backup`        : salinan lengkap data per toko (katalog, piutang, pengeluaran,
                             retur, supplier, PO, pelanggan, stok opname, log aktivitas,
                             status setoran, shift). 1 baris per toko_id.
   - `kasir_produk_stok`   : stok otoritatif per produk (sumber kebenaran validasi online).
   - `kasir_laporan`       : laporan transaksi per bulan (array JSON).
   - `kasir_laporan_item`  : laporan transaksi per item (untuk realtime pull).
   - `kasir_stock_checkout`: catatan setiap checkout stok atomik + konflik offline.

3. Fungsi Baru (SECURITY DEFINER, dipanggil aplikasi via RPC)
   - `kasir_sync_merge_backup`                  : simpan backup gabungan per toko.
   - `kasir_sync_merge_laporan`                 : merge laporan per bulan + per item.
   - `kasir_sync_setoran_status`                : merge status setoran per tanggal.
   - `kasir_sync_shift`                         : merge data shift berdasarkan id.
   - `sinarlogam_sync_catalog_stock_v1`         : set stok produk ke cloud.
   - `sinarlogam_atomic_stock_checkout_v2`      : checkout stok atomik (validasi stok cloud,
                                                 tolak bila hasil minus, catat konflik).
   - `sinarlogam_stock_checkout_status_v2`      : cek status satu checkout.
   - `sinarlogam_reconcile_offline_checkout_v1` : rekonsiliasi transaksi offline,
                                                 konflik dicatat tidak dibuang.
   - `sinarlogam_list_offline_conflicts_v1`     : daftar checkout yang perlu review.
   - `sinarlogam_review_offline_conflict_v1`    : tandai konflik sudah ditinjau.

4. Keamanan
   - RLS AKTIF di semua tabel. Aplikasi ini single-tenant tanpa login Supabase
     (login lokal PIN perangkat), semua klien memakai anon key, dan datanya
     memang sengaja dibagi antar perangkat toko yang sama — maka policy
     `USING (true)` untuk anon + authenticated adalah DISENGADJA, terdokumentasi di sini.
   - 4 policy terpisah per tabel (SELECT/INSERT/UPDATE/DELETE), tanpa FOR ALL.
   - GRANT eksplisit SELECT/INSERT/UPDATE/DELETE ke anon + authenticated.
   - Fungsi: REVOKE dari PUBLIC, GRANT EXECUTE ke anon + authenticated.
   - Realtime: tabel backup/stok/laporan_item didaftarkan ke publikasi supabase_realtime.
5. Catatan
   - Semua DDL idempotent (IF NOT EXISTS / drop-first) agar aman dijalankan ulang.
*/

-- ============ 1. TABEL ============
CREATE TABLE IF NOT EXISTS kasir_backup (
  toko_id text PRIMARY KEY,
  katalog jsonb NOT NULL DEFAULT '[]'::jsonb,
  ph jsonb NOT NULL DEFAULT '[]'::jsonb,
  pengeluaran jsonb NOT NULL DEFAULT '[]'::jsonb,
  retur jsonb NOT NULL DEFAULT '[]'::jsonb,
  supplier jsonb NOT NULL DEFAULT '[]'::jsonb,
  po jsonb NOT NULL DEFAULT '[]'::jsonb,
  pelanggan jsonb NOT NULL DEFAULT '[]'::jsonb,
  stok_opname jsonb NOT NULL DEFAULT '[]'::jsonb,
  activity_log jsonb NOT NULL DEFAULT '[]'::jsonb,
  setoran_status jsonb NOT NULL DEFAULT '{}'::jsonb,
  shifts jsonb NOT NULL DEFAULT '[]'::jsonb,
  updated_by_device text,
  updated_by_name text,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS kasir_produk_stok (
  toko_id text NOT NULL,
  produk_id text NOT NULL,
  produk jsonb,
  stok numeric NOT NULL DEFAULT 0,
  updated_by_device text,
  updated_by_name text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (toko_id, produk_id)
);

CREATE TABLE IF NOT EXISTS kasir_laporan (
  toko_id text NOT NULL,
  bulan text NOT NULL,
  data jsonb NOT NULL DEFAULT '[]'::jsonb,
  updated_by_device text,
  updated_by_name text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (toko_id, bulan)
);

CREATE TABLE IF NOT EXISTS kasir_laporan_item (
  toko_id text NOT NULL,
  bulan text NOT NULL,
  item_id text NOT NULL,
  data jsonb,
  updated_by_device text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (toko_id, bulan, item_id)
);

CREATE TABLE IF NOT EXISTS kasir_stock_checkout (
  toko_id text NOT NULL,
  checkout_id text NOT NULL,
  bulan text,
  items jsonb NOT NULL DEFAULT '[]'::jsonb,
  laporan jsonb NOT NULL DEFAULT '[]'::jsonb,
  device_id text,
  device_name text,
  status text NOT NULL DEFAULT 'TERPROSES',
  processed_at timestamptz,
  offline_conflicts jsonb NOT NULL DEFAULT '[]'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (toko_id, checkout_id)
);

CREATE INDEX IF NOT EXISTS idx_kasir_produk_stok_toko ON kasir_produk_stok (toko_id);
CREATE INDEX IF NOT EXISTS idx_kasir_laporan_item_bulan ON kasir_laporan_item (toko_id, bulan);
CREATE INDEX IF NOT EXISTS idx_kasir_stock_checkout_status ON kasir_stock_checkout (toko_id, status);

-- ============ 2. RLS ============
ALTER TABLE kasir_backup ENABLE ROW LEVEL SECURITY;
ALTER TABLE kasir_produk_stok ENABLE ROW LEVEL SECURITY;
ALTER TABLE kasir_laporan ENABLE ROW LEVEL SECURITY;
ALTER TABLE kasir_laporan_item ENABLE ROW LEVEL SECURITY;
ALTER TABLE kasir_stock_checkout ENABLE ROW LEVEL SECURITY;

-- Data ini sengaja publik-antar-perangkat toko yang sama (single-tenant tanpa auth Supabase).
DROP POLICY IF EXISTS "backup_read" ON kasir_backup;
CREATE POLICY "backup_read" ON kasir_backup FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "backup_insert" ON kasir_backup;
CREATE POLICY "backup_insert" ON kasir_backup FOR INSERT TO anon, authenticated WITH CHECK (true);
DROP POLICY IF EXISTS "backup_update" ON kasir_backup;
CREATE POLICY "backup_update" ON kasir_backup FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS "backup_delete" ON kasir_backup;
CREATE POLICY "backup_delete" ON kasir_backup FOR DELETE TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "produk_stok_read" ON kasir_produk_stok;
CREATE POLICY "produk_stok_read" ON kasir_produk_stok FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "produk_stok_insert" ON kasir_produk_stok;
CREATE POLICY "produk_stok_insert" ON kasir_produk_stok FOR INSERT TO anon, authenticated WITH CHECK (true);
DROP POLICY IF EXISTS "produk_stok_update" ON kasir_produk_stok;
CREATE POLICY "produk_stok_update" ON kasir_produk_stok FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS "produk_stok_delete" ON kasir_produk_stok;
CREATE POLICY "produk_stok_delete" ON kasir_produk_stok FOR DELETE TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "laporan_read" ON kasir_laporan;
CREATE POLICY "laporan_read" ON kasir_laporan FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "laporan_insert" ON kasir_laporan;
CREATE POLICY "laporan_insert" ON kasir_laporan FOR INSERT TO anon, authenticated WITH CHECK (true);
DROP POLICY IF EXISTS "laporan_update" ON kasir_laporan;
CREATE POLICY "laporan_update" ON kasir_laporan FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS "laporan_delete" ON kasir_laporan;
CREATE POLICY "laporan_delete" ON kasir_laporan FOR DELETE TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "laporan_item_read" ON kasir_laporan_item;
CREATE POLICY "laporan_item_read" ON kasir_laporan_item FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "laporan_item_insert" ON kasir_laporan_item;
CREATE POLICY "laporan_item_insert" ON kasir_laporan_item FOR INSERT TO anon, authenticated WITH CHECK (true);
DROP POLICY IF EXISTS "laporan_item_update" ON kasir_laporan_item;
CREATE POLICY "laporan_item_update" ON kasir_laporan_item FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS "laporan_item_delete" ON kasir_laporan_item;
CREATE POLICY "laporan_item_delete" ON kasir_laporan_item FOR DELETE TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "checkout_read" ON kasir_stock_checkout;
CREATE POLICY "checkout_read" ON kasir_stock_checkout FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "checkout_insert" ON kasir_stock_checkout;
CREATE POLICY "checkout_insert" ON kasir_stock_checkout FOR INSERT TO anon, authenticated WITH CHECK (true);
DROP POLICY IF EXISTS "checkout_update" ON kasir_stock_checkout;
CREATE POLICY "checkout_update" ON kasir_stock_checkout FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS "checkout_delete" ON kasir_stock_checkout;
CREATE POLICY "checkout_delete" ON kasir_stock_checkout FOR DELETE TO anon, authenticated USING (true);

-- ============ 3. GRANT ============
GRANT SELECT, INSERT, UPDATE, DELETE ON kasir_backup TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON kasir_produk_stok TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON kasir_laporan TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON kasir_laporan_item TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON kasir_stock_checkout TO anon, authenticated;

-- ============ 4. REALTIME ============
DO $$
BEGIN
  BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE kasir_backup;
  EXCEPTION WHEN duplicate_object THEN NULL;
  END;
  BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE kasir_produk_stok;
  EXCEPTION WHEN duplicate_object THEN NULL;
  END;
  BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE kasir_laporan_item;
  EXCEPTION WHEN duplicate_object THEN NULL;
  END;
END $$;

-- ============ 5. FUNGSI BANTU ============
-- Gabung dua array jsonb, dedupe berdasarkan field "id" (nilai incoming menang).
CREATE OR REPLACE FUNCTION _sl_merge_jsonb_arrays(existing jsonb, incoming jsonb)
RETURNS jsonb
LANGUAGE sql STABLE
SET search_path = public
AS $$
  SELECT COALESCE(
    jsonb_agg(val ORDER BY ord),
    '[]'::jsonb)
  FROM (
    SELECT t.val AS val, t.ord AS ord
    FROM jsonb_array_elements(COALESCE(existing, '[]'::jsonb)) WITH ORDINALITY AS t(val, ord)
    WHERE t.val->>'id' IS NULL
       OR NOT EXISTS (
         SELECT 1
         FROM jsonb_array_elements(COALESCE(incoming, '[]'::jsonb)) AS i(val)
         WHERE i.val->>'id' IS NOT NULL AND i.val->>'id' = t.val->>'id'
       )
    UNION ALL
    SELECT n.val AS val, n.ord + 1000000 AS ord
    FROM jsonb_array_elements(COALESCE(incoming, '[]'::jsonb)) WITH ORDINALITY AS n(val, ord)
  ) merged
$$;

-- ============ 6. FUNGSI SINKRON UTAMA ============
CREATE OR REPLACE FUNCTION kasir_sync_merge_backup(p_payload jsonb)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_toko text := COALESCE(p_payload->>'toko_id', 'sinar_logam');
BEGIN
  INSERT INTO kasir_backup (toko_id, katalog, ph, pengeluaran, retur, supplier, po, pelanggan,
                            stok_opname, activity_log, updated_by_device, updated_by_name, updated_at)
  VALUES (v_toko,
          COALESCE(p_payload->'katalog', '[]'::jsonb),
          COALESCE(p_payload->'ph', '[]'::jsonb),
          COALESCE(p_payload->'pengeluaran', '[]'::jsonb),
          COALESCE(p_payload->'retur', '[]'::jsonb),
          COALESCE(p_payload->'supplier', '[]'::jsonb),
          COALESCE(p_payload->'po', '[]'::jsonb),
          COALESCE(p_payload->'pelanggan', '[]'::jsonb),
          COALESCE(p_payload->'stok_opname', '[]'::jsonb),
          COALESCE(p_payload->'activity_log', '[]'::jsonb),
          p_payload->>'updated_by_device',
          p_payload->>'updated_by_name',
          now())
  ON CONFLICT (toko_id) DO UPDATE SET
    katalog = COALESCE(p_payload->'katalog', kasir_backup.katalog),
    ph = COALESCE(p_payload->'ph', kasir_backup.ph),
    pengeluaran = COALESCE(p_payload->'pengeluaran', kasir_backup.pengeluaran),
    retur = COALESCE(p_payload->'retur', kasir_backup.retur),
    supplier = COALESCE(p_payload->'supplier', kasir_backup.supplier),
    po = COALESCE(p_payload->'po', kasir_backup.po),
    pelanggan = COALESCE(p_payload->'pelanggan', kasir_backup.pelanggan),
    stok_opname = COALESCE(p_payload->'stok_opname', kasir_backup.stok_opname),
    activity_log = COALESCE(p_payload->'activity_log', kasir_backup.activity_log),
    updated_by_device = p_payload->>'updated_by_device',
    updated_by_name = p_payload->>'updated_by_name',
    updated_at = now();
END $$;

CREATE OR REPLACE FUNCTION kasir_sync_merge_laporan(p_toko_id text, p_bulan text, p_data jsonb,
                                                    p_device_id text, p_device_name text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_existing jsonb;
  v_merged jsonb;
  v_item jsonb;
  v_item_id text;
BEGIN
  SELECT data INTO v_existing FROM kasir_laporan WHERE toko_id = p_toko_id AND bulan = p_bulan;
  v_merged := _sl_merge_jsonb_arrays(v_existing, p_data);

  UPDATE kasir_laporan SET
    data = COALESCE((SELECT jsonb_agg(val ORDER BY ord) FROM (
                       SELECT val, ord FROM jsonb_array_elements(v_merged) WITH ORDINALITY AS t(val, ord)
                       WHERE val->>'_deleted' IS DISTINCT FROM 'true'
                     ) keep), '[]'::jsonb),
    updated_by_device = p_device_id,
    updated_by_name = p_device_name,
    updated_at = now()
  WHERE toko_id = p_toko_id AND bulan = p_bulan;

  IF NOT FOUND THEN
    INSERT INTO kasir_laporan (toko_id, bulan, data, updated_by_device, updated_by_name)
    VALUES (p_toko_id, p_bulan,
            COALESCE((SELECT jsonb_agg(val ORDER BY ord) FROM (
                        SELECT val, ord FROM jsonb_array_elements(v_merged) WITH ORDINALITY AS t(val, ord)
                        WHERE val->>'_deleted' IS DISTINCT FROM 'true'
                      ) keep), '[]'::jsonb),
            p_device_id, p_device_name);
  END IF;

  FOR v_item IN SELECT * FROM jsonb_array_elements(COALESCE(p_data, '[]'::jsonb))
  LOOP
    v_item_id := COALESCE(v_item->>'id', md5(v_item::text));
    INSERT INTO kasir_laporan_item (toko_id, bulan, item_id, data, updated_by_device)
    VALUES (p_toko_id, p_bulan, v_item_id, v_item, p_device_id)
    ON CONFLICT (toko_id, bulan, item_id) DO UPDATE SET
      data = v_item,
      updated_by_device = p_device_id,
      updated_at = now();
  END LOOP;
END $$;

CREATE OR REPLACE FUNCTION kasir_sync_setoran_status(p_toko_id text, p_tanggal text, p_status jsonb,
                                                     p_device_id text, p_device_name text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_map jsonb;
BEGIN
  SELECT setoran_status INTO v_map FROM kasir_backup WHERE toko_id = p_toko_id;
  v_map := COALESCE(v_map, '{}'::jsonb) || jsonb_build_object(p_tanggal, p_status);

  INSERT INTO kasir_backup (toko_id, setoran_status, updated_by_device, updated_by_name)
  VALUES (p_toko_id, v_map, p_device_id, p_device_name)
  ON CONFLICT (toko_id) DO UPDATE SET
    setoran_status = v_map,
    updated_by_device = p_device_id,
    updated_by_name = p_device_name,
    updated_at = now();

  RETURN v_map;
END $$;

CREATE OR REPLACE FUNCTION kasir_sync_shift(p_toko_id text, p_shift jsonb,
                                            p_device_id text, p_device_name text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_existing jsonb;
  v_merged jsonb;
BEGIN
  SELECT shifts INTO v_existing FROM kasir_backup WHERE toko_id = p_toko_id;
  v_merged := _sl_merge_jsonb_arrays(v_existing, jsonb_build_array(p_shift));

  INSERT INTO kasir_backup (toko_id, shifts, updated_by_device, updated_by_name)
  VALUES (p_toko_id, v_merged, p_device_id, p_device_name)
  ON CONFLICT (toko_id) DO UPDATE SET
    shifts = v_merged,
    updated_by_device = p_device_id,
    updated_by_name = p_device_name,
    updated_at = now();

  RETURN v_merged;
END $$;

CREATE OR REPLACE FUNCTION sinarlogam_sync_catalog_stock_v1(p_toko_id text, p_produk jsonb,
                                                            p_stok_sebelumnya numeric,
                                                            p_device_id text, p_device_name text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_produk_id text := p_produk->>'id';
  v_stok numeric := COALESCE((p_produk->>'stok')::numeric, 0);
BEGIN
  INSERT INTO kasir_produk_stok (toko_id, produk_id, produk, stok, updated_by_device, updated_by_name, updated_at)
  VALUES (p_toko_id, v_produk_id, p_produk, v_stok, p_device_id, p_device_name, now())
  ON CONFLICT (toko_id, produk_id) DO UPDATE SET
    produk = p_produk,
    stok = v_stok,
    updated_by_device = p_device_id,
    updated_by_name = p_device_name,
    updated_at = now();

  RETURN p_produk || jsonb_build_object('stok', v_stok);
END $$;

-- ============ 7. CHECKOUT ATOMIK ============
CREATE OR REPLACE FUNCTION sinarlogam_atomic_stock_checkout_v2(p_toko_id text, p_checkout_id text,
                                                               p_bulan text, p_items jsonb,
                                                               p_laporan jsonb,
                                                               p_device_id text, p_device_name text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_item jsonb;
  v_produk_id text;
  v_qty numeric;
  v_final_lokal numeric;
  v_current numeric;
  v_cloud_final numeric;
  v_produk jsonb;
  v_catalog jsonb := '[]'::jsonb;
BEGIN
  FOR v_item IN SELECT * FROM jsonb_array_elements(COALESCE(p_items, '[]'::jsonb))
  LOOP
    v_produk_id := v_item->>'id';
    v_qty := COALESCE((v_item->>'qty')::numeric, 0);
    v_produk := v_item->'new_product';
    v_final_lokal := COALESCE((v_produk->>'stok')::numeric, 0);

    SELECT stok INTO v_current FROM kasir_produk_stok WHERE toko_id = p_toko_id AND produk_id = v_produk_id;

    IF v_current IS NULL THEN
      v_cloud_final := v_final_lokal;
    ELSE
      v_cloud_final := v_current + v_qty;
    END IF;

    IF v_cloud_final < 0 THEN
      RAISE EXCEPTION 'STOK_CLOUD_TIDAK_CUKUP: % (butuh %, tersedia %)',
        COALESCE(v_produk->>'nama', v_produk_id), abs(v_qty), v_current;
    END IF;

    INSERT INTO kasir_produk_stok (toko_id, produk_id, produk, stok, updated_by_device, updated_by_name, updated_at)
    VALUES (p_toko_id, v_produk_id, v_produk, v_cloud_final, p_device_id, p_device_name, now())
    ON CONFLICT (toko_id, produk_id) DO UPDATE SET
      produk = v_produk,
      stok = v_cloud_final,
      updated_by_device = p_device_id,
      updated_by_name = p_device_name,
      updated_at = now();

    v_catalog := v_catalog || jsonb_build_array(v_produk || jsonb_build_object('stok', v_cloud_final));
  END LOOP;

  PERFORM kasir_sync_merge_laporan(p_toko_id, p_bulan, p_laporan, p_device_id, p_device_name);

  INSERT INTO kasir_stock_checkout (toko_id, checkout_id, bulan, items, laporan, device_id, device_name,
                                    status, processed_at)
  VALUES (p_toko_id, p_checkout_id, p_bulan, COALESCE(p_items, '[]'::jsonb), COALESCE(p_laporan, '[]'::jsonb),
          p_device_id, p_device_name, 'TERPROSES', now())
  ON CONFLICT (toko_id, checkout_id) DO UPDATE SET
    items = COALESCE(p_items, kasir_stock_checkout.items),
    laporan = COALESCE(p_laporan, kasir_stock_checkout.laporan),
    status = 'TERPROSES',
    processed_at = now();

  RETURN jsonb_build_object('ok', true, 'catalog', v_catalog, 'conflicts', '[]'::jsonb,
                            'processed_at', to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'));
END $$;

CREATE OR REPLACE FUNCTION sinarlogam_stock_checkout_status_v2(p_toko_id text, p_checkout_id text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_row kasir_stock_checkout%ROWTYPE;
BEGIN
  SELECT * INTO v_row FROM kasir_stock_checkout
  WHERE toko_id = p_toko_id AND checkout_id = p_checkout_id;
  IF NOT FOUND THEN
    RETURN jsonb_build_object('status', 'TIDAK_ADA', 'checkout_id', p_checkout_id);
  END IF;
  RETURN to_jsonb(v_row);
END $$;

-- ============ 8. REKONSILIASI OFFLINE ============
CREATE OR REPLACE FUNCTION sinarlogam_reconcile_offline_checkout_v1(p_toko_id text, p_checkout_id text,
                                                                    p_bulan text, p_items jsonb,
                                                                    p_laporan jsonb,
                                                                    p_device_id text, p_device_name text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_item jsonb;
  v_produk_id text;
  v_qty numeric;
  v_current numeric;
  v_cloud_final numeric;
  v_produk jsonb;
  v_catalog jsonb := '[]'::jsonb;
  v_conflicts jsonb := '[]'::jsonb;
BEGIN
  FOR v_item IN SELECT * FROM jsonb_array_elements(COALESCE(p_items, '[]'::jsonb))
  LOOP
    v_produk_id := v_item->>'id';
    v_qty := COALESCE((v_item->>'qty')::numeric, 0);
    v_produk := v_item->'new_product';

    SELECT stok INTO v_current FROM kasir_produk_stok WHERE toko_id = p_toko_id AND produk_id = v_produk_id;

    IF v_current IS NULL THEN
      v_cloud_final := COALESCE((v_produk->>'stok')::numeric, 0);
    ELSE
      v_cloud_final := v_current + v_qty;
    END IF;

    IF v_cloud_final < 0 THEN
      v_conflicts := v_conflicts || jsonb_build_object(
        'produk_id', v_produk_id,
        'nama', COALESCE(v_produk->>'nama', v_produk_id),
        'selisih', abs(v_cloud_final));
      CONTINUE;
    END IF;

    INSERT INTO kasir_produk_stok (toko_id, produk_id, produk, stok, updated_by_device, updated_by_name, updated_at)
    VALUES (p_toko_id, v_produk_id, v_produk, v_cloud_final, p_device_id, p_device_name, now())
    ON CONFLICT (toko_id, produk_id) DO UPDATE SET
      produk = v_produk,
      stok = v_cloud_final,
      updated_by_device = p_device_id,
      updated_by_name = p_device_name,
      updated_at = now();

    v_catalog := v_catalog || jsonb_build_array(v_produk || jsonb_build_object('stok', v_cloud_final));
  END LOOP;

  PERFORM kasir_sync_merge_laporan(p_toko_id, p_bulan, p_laporan, p_device_id, p_device_name);

  INSERT INTO kasir_stock_checkout (toko_id, checkout_id, bulan, items, laporan, device_id, device_name,
                                    status, processed_at, offline_conflicts)
  VALUES (p_toko_id, p_checkout_id, p_bulan, COALESCE(p_items, '[]'::jsonb), COALESCE(p_laporan, '[]'::jsonb),
          p_device_id, p_device_name,
          CASE WHEN jsonb_array_length(v_conflicts) > 0 THEN 'PERLU_REVIEW' ELSE 'TERPROSES' END,
          now(), v_conflicts)
  ON CONFLICT (toko_id, checkout_id) DO UPDATE SET
    status = CASE WHEN jsonb_array_length(v_conflicts) > 0 THEN 'PERLU_REVIEW' ELSE 'TERPROSES' END,
    processed_at = now(),
    offline_conflicts = v_conflicts;

  RETURN jsonb_build_object('catalog', v_catalog, 'conflicts', v_conflicts,
                            'processed_at', to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'));
END $$;

CREATE OR REPLACE FUNCTION sinarlogam_list_offline_conflicts_v1(p_toko_id text, p_limit int DEFAULT 100)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_out jsonb;
BEGIN
  SELECT COALESCE(jsonb_agg(to_jsonb(row_data) ORDER BY row_data.created_at DESC), '[]'::jsonb)
  INTO v_out
  FROM (SELECT * FROM kasir_stock_checkout
        WHERE toko_id = p_toko_id AND status = 'PERLU_REVIEW'
        ORDER BY created_at DESC
        LIMIT GREATEST(1, COALESCE(p_limit, 100))) AS row_data;
  RETURN v_out;
END $$;

CREATE OR REPLACE FUNCTION sinarlogam_review_offline_conflict_v1(p_toko_id text, p_checkout_id text,
                                                                 p_note text, p_reviewed_by text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_note text := COALESCE(p_note, '');
  v_by text := COALESCE(p_reviewed_by, '');
BEGIN
  UPDATE kasir_stock_checkout SET
    status = 'SELESAI',
    device_name = COALESCE(device_name, '') || ' | direview oleh ' || v_by || CASE WHEN v_note <> '' THEN ': ' || v_note ELSE '' END
  WHERE toko_id = p_toko_id AND checkout_id = p_checkout_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Checkout % tidak ditemukan', p_checkout_id;
  END IF;

  RETURN jsonb_build_object('ok', true, 'checkout_id', p_checkout_id, 'status', 'SELESAI');
END $$;

-- ============ 9. GRANT FUNGSI ============
REVOKE EXECUTE ON FUNCTION kasir_sync_merge_backup(jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION kasir_sync_merge_backup(jsonb) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION kasir_sync_merge_laporan(text, text, jsonb, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION kasir_sync_merge_laporan(text, text, jsonb, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION kasir_sync_setoran_status(text, text, jsonb, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION kasir_sync_setoran_status(text, text, jsonb, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION kasir_sync_shift(text, jsonb, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION kasir_sync_shift(text, jsonb, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_sync_catalog_stock_v1(text, jsonb, numeric, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_sync_catalog_stock_v1(text, jsonb, numeric, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_atomic_stock_checkout_v2(text, text, text, jsonb, jsonb, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_atomic_stock_checkout_v2(text, text, text, jsonb, jsonb, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_stock_checkout_status_v2(text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_stock_checkout_status_v2(text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_reconcile_offline_checkout_v1(text, text, text, jsonb, jsonb, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_reconcile_offline_checkout_v1(text, text, text, jsonb, jsonb, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_list_offline_conflicts_v1(text, int) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_list_offline_conflicts_v1(text, int) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION sinarlogam_review_offline_conflict_v1(text, text, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION sinarlogam_review_offline_conflict_v1(text, text, text, text) TO anon, authenticated;

REVOKE EXECUTE ON FUNCTION _sl_merge_jsonb_arrays(jsonb, jsonb) FROM PUBLIC, anon;
