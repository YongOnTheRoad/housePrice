-- REQ-001 数据表结构 DDL（SQLite，由 Django 模型 web/models.py 生成）
-- 生成日期：2026-12-21；2027-01-01 补充历史快照表 raw_monthly_deal_history

CREATE TABLE "dim_house_type" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "raw_term" varchar(20) NOT NULL UNIQUE, "canonical_name" varchar(20) NOT NULL, "caliber_note" varchar(200) NOT NULL);

CREATE TABLE "raw_monthly_deal" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "period_label" varchar(20) NOT NULL, "period_start" varchar(7) NOT NULL, "period_end" varchar(7) NOT NULL, "district" varchar(20) NOT NULL, "house_type" varchar(20) NOT NULL, "stage" varchar(10) NOT NULL, "deal_count" integer NULL, "deal_area" decimal NULL, "avg_price" decimal NULL, "unit" varchar(40) NOT NULL, "data_status" varchar(20) NOT NULL, "evidence" text NOT NULL, "source_url" varchar(500) NOT NULL, "crawl_time" datetime NOT NULL, CONSTRAINT "uniq_deal_period_district_type_stage" UNIQUE ("period_start", "period_end", "district", "house_type", "stage"));
CREATE INDEX "raw_monthly_distric_326251_idx" ON "raw_monthly_deal" ("district", "house_type");

CREATE TABLE "crawl_log" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "period_label" varchar(20) NOT NULL, "period_start" varchar(7) NOT NULL, "period_end" varchar(7) NOT NULL, "source_url" varchar(500) NOT NULL, "status" varchar(10) NOT NULL, "retry_count" integer NOT NULL, "record_count" integer NOT NULL, "error" text NOT NULL, "started_at" datetime NOT NULL, "finished_at" datetime NOT NULL);

-- 历史快照表：每次月度采集/人工导入/计算回填使记录发生变化时追加一行，旧数据保留不删
CREATE TABLE "raw_monthly_deal_history" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "period_label" varchar(20) NOT NULL, "period_start" varchar(7) NOT NULL, "period_end" varchar(7) NOT NULL, "district" varchar(20) NOT NULL, "house_type" varchar(20) NOT NULL, "stage" varchar(10) NOT NULL, "deal_count" integer NULL, "deal_area" decimal NULL, "avg_price" decimal NULL, "unit" varchar(40) NOT NULL, "data_status" varchar(20) NOT NULL, "evidence" text NOT NULL, "source_url" varchar(500) NOT NULL, "crawl_time" datetime NULL, "captured_at" datetime NOT NULL, "change_type" varchar(20) NOT NULL);
CREATE INDEX "raw_monthly_deal_history_captured_at_5b2799c9" ON "raw_monthly_deal_history" ("captured_at");
CREATE INDEX "raw_monthly_period__ba4d28_idx" ON "raw_monthly_deal_history" ("period_start", "district", "house_type", "stage");

