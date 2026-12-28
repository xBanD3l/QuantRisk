-- Store the full analysis so it can be reopened and exported later.
-- Existing row-level security on public.analyses already limits rows to their owner.
alter table public.analyses add column if not exists payload jsonb;

-- The signup trigger still runs; this only stops the function being called through the API.
revoke execute on function public.handle_new_user() from public, anon, authenticated;
