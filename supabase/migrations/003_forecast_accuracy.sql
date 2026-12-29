-- Only the backend may supply inputs to public Forecast Accuracy statistics.
-- Keep this separate from analyses, which users can edit themselves.
create table public.forecast_accuracy (
  analysis_id uuid primary key,
  ticker text not null,
  analysis_time timestamptz not null,
  horizon_days integer not null check (horizon_days between 1 and 365),
  model_results jsonb not null check (jsonb_typeof(model_results) = 'array'),
  calibration jsonb
);

alter table public.forecast_accuracy enable row level security;
revoke all on public.forecast_accuracy from public, anon, authenticated;
grant select, insert, update on public.forecast_accuracy to service_role;
