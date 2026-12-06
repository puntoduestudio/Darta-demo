-- The Edge Functions write with the service role. This project does not grant table rights to service_role by default
-- (only REFERENCES, TRIGGER, TRUNCATE came through), so the first test payment failed with "permission denied for table
-- darta_orders" and the rate limiter could not count. Grant exactly what the functions use; anon and authenticated stay revoked.
grant select, insert, update, delete on public.darta_orders    to service_role;
grant select, insert, update, delete on public.darta_rate_hits to service_role;
grant select, insert, update, delete on public.darta_cards     to service_role;
