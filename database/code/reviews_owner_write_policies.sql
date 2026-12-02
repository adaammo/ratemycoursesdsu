-- Allow logged-in users to update/delete only their own reviews.
-- Run this in the Supabase SQL Editor if you are NOT using SUPABASE_SERVICE_ROLE_KEY.

create policy "Owners can update their reviews"
on public.reviews
for update
to authenticated
using (auth.uid() = user_id)
with check (auth.uid() = user_id);

create policy "Owners can delete their reviews"
on public.reviews
for delete
to authenticated
using (auth.uid() = user_id);
