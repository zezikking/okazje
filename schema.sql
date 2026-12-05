-- Wklej całość w Supabase: SQL Editor -> New query -> Run

create table if not exists public.deals (
  id bigint generated always as identity primary key,
  source text not null,
  ext_id text not null,
  title text not null,
  url text not null,
  merchant text,
  price numeric,
  old_price numeric,
  discount integer,
  category text not null default 'Inne',
  image text,
  votes integer not null default 0,
  published timestamptz,
  first_seen timestamptz not null default now(),
  last_seen timestamptz not null default now(),
  unique (source, ext_id)
);
create index if not exists deals_discount_idx on public.deals (discount);
create index if not exists deals_last_seen_idx on public.deals (last_seen);

create table if not exists public.opinions (
  id bigint generated always as identity primary key,
  deal_id bigint not null references public.deals(id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  nick text not null default '',
  stars integer not null check (stars between 1 and 5),
  text text not null check (char_length(text) between 3 and 1000),
  created timestamptz not null default now()
);
create index if not exists opinions_deal_idx on public.opinions (deal_id, created desc);

create table if not exists public.scans (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  source text not null,
  ok boolean not null,
  items integer not null default 0,
  error text
);

-- Wpis opinii: nick bierzemy z konta, pilnujemy odstępu 20 sekund między opiniami
create or replace function public.opinions_before_insert()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  new.user_id := auth.uid();
  if new.user_id is null then
    raise exception 'Zaloguj się, aby dodać opinię';
  end if;
  if exists (
    select 1 from public.opinions
    where user_id = new.user_id and created > now() - interval '20 seconds'
  ) then
    raise exception 'Poczekaj chwilę przed kolejną opinią';
  end if;
  select coalesce(raw_user_meta_data->>'nick', 'użytkownik')
    into new.nick from auth.users where id = new.user_id;
  new.text := btrim(new.text);
  new.created := now();
  return new;
end;
$$;

drop trigger if exists opinions_before_insert on public.opinions;
create trigger opinions_before_insert
  before insert on public.opinions
  for each row execute function public.opinions_before_insert();

-- Uprawnienia (Row Level Security)
alter table public.deals enable row level security;
alter table public.opinions enable row level security;
alter table public.scans enable row level security;

drop policy if exists "oferty widoczne dla wszystkich" on public.deals;
create policy "oferty widoczne dla wszystkich" on public.deals
  for select to anon, authenticated using (true);

drop policy if exists "opinie widoczne dla wszystkich" on public.opinions;
create policy "opinie widoczne dla wszystkich" on public.opinions
  for select to anon, authenticated using (true);

drop policy if exists "zalogowani dodają opinie" on public.opinions;
create policy "zalogowani dodają opinie" on public.opinions
  for insert to authenticated with check (user_id = auth.uid());

-- tabela scans: brak polityk = niewidoczna dla strony (skaner używa klucza serwisowego)
-- zapisywać oferty może tylko skaner (klucz serwisowy omija zabezpieczenia)
revoke insert, update, delete on public.deals from anon, authenticated;
revoke update, delete on public.opinions from anon, authenticated;
