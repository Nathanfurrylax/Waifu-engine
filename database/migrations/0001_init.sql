-- Schéma Supabase / PostgreSQL du Waifu Recommendation Engine.
-- Le backend utilise la clé de service (qui contourne la RLS) ; la RLS protège tout accès direct depuis un client.
create extension if not exists vector;

create table characters (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  source text not null default 'custom',        -- 'anilist' | 'myanimelist' | 'custom'
  external_id text,
  description text,
  image_url text,
  universe text,
  created_at timestamptz default now(),
  unique (source, external_id)
);

create table traits (
  id uuid primary key default gen_random_uuid(),
  category text not null,   -- personality, archetype, appearance, style, species, abilities, relational, universe, role
  value text not null,
  unique (category, value)
);

create table character_traits (
  character_id uuid references characters(id) on delete cascade,
  trait_id uuid references traits(id) on delete cascade,
  intensity float not null default 1.0 check (intensity between 0 and 1),
  confidence float not null default 1.0 check (confidence between 0 and 1),
  provenance text not null default 'manual',    -- manual | api | auto
  primary key (character_id, trait_id)
);

create table character_embeddings (
  character_id uuid references characters(id) on delete cascade,
  model_name text not null,
  embedding vector(384) not null,               -- adapter à la dimension du modèle
  updated_at timestamptz default now(),
  primary key (character_id, model_name)
);

-- Journal d'événements : source de vérité des interactions.
create table interaction_events (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  character_id uuid not null references characters(id) on delete cascade,
  event_type text not null check (event_type in (
    'favorite_added','favorite_removed','rating_created','rating_updated',
    'feedback_changed','not_interested')),
  payload jsonb not null default '{}',
  created_at timestamptz default now()
);

create table favorites (
  user_id uuid references auth.users(id) on delete cascade,
  character_id uuid references characters(id) on delete cascade,
  created_at timestamptz default now(),
  primary key (user_id, character_id)
);

create table ratings (
  user_id uuid references auth.users(id) on delete cascade,
  character_id uuid references characters(id) on delete cascade,
  score smallint not null check (score between 1 and 10),
  updated_at timestamptz default now(),
  primary key (user_id, character_id)
);

create table feedback (
  user_id uuid references auth.users(id) on delete cascade,
  character_id uuid references characters(id) on delete cascade,
  value text not null check (value in ('like','neutral','dislike','not_interested')),
  updated_at timestamptz default now(),
  primary key (user_id, character_id)
);

create table user_preferences (
  user_id uuid primary key references auth.users(id) on delete cascade,
  profile jsonb not null default '{}',
  exploration_mix jsonb not null default '{"direct":0.40,"similar_discovery":0.35,"free_exploration":0.25}',
  updated_at timestamptz default now()
);

create table user_trait_weights (
  user_id uuid not null references auth.users(id) on delete cascade,
  trait_id uuid not null references traits(id),
  weight float not null default 1.0 check (weight between 0 and 3),
  confidence float not null default 0.0 check (confidence between 0 and 1),
  positive_count integer default 0,
  negative_count integer default 0,
  updated_at timestamptz default now(),
  primary key (user_id, trait_id)
);

create table recommendation_models (
  id uuid primary key default gen_random_uuid(),
  version text not null unique,
  kind text not null,                -- weighted | lightgbm ...
  metrics jsonb,
  created_at timestamptz default now()
);

create table recommendation_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  meta jsonb not null default '{}',
  created_at timestamptz default now()
);

create table recommendations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  session_id uuid references recommendation_sessions(id),
  character_id uuid not null references characters(id),
  model_id uuid references recommendation_models(id),
  model_version text not null default '1.0.0',
  position integer not null default 0,
  compatibility float not null,
  confidence float not null,
  category text not null check (category in ('direct','similar_discovery','free_exploration')),
  reasons jsonb not null default '[]',
  text jsonb not null default '[]',
  parts jsonb not null default '{}',
  created_at timestamptz default now()
);
create index on recommendations (user_id, created_at desc);
create index on interaction_events (user_id, id);

-- Lien entre un compte Discord et un utilisateur (créé par le backend avec la clé de service).
create table discord_links (
  discord_id text primary key,
  user_id uuid not null unique references auth.users(id) on delete cascade,
  created_at timestamptz default now()
);
alter table discord_links enable row level security;   -- aucune policy : accessible uniquement via la clé de service

create table recommendation_events (
  id bigint generated always as identity primary key,
  recommendation_id uuid not null references recommendations(id) on delete cascade,
  event_type text not null,          -- shown | opened | favorited | dismissed ...
  created_at timestamptz default now()
);

-- RLS : catalogue public en lecture, données utilisateur privées.
alter table characters enable row level security;
alter table traits enable row level security;
alter table character_traits enable row level security;
create policy "catalogue lisible" on characters for select using (true);
create policy "traits lisibles" on traits for select using (true);
create policy "character_traits lisibles" on character_traits for select using (true);

do $$
declare t text;
begin
  foreach t in array array['interaction_events','favorites','ratings','feedback',
    'user_preferences','user_trait_weights','recommendations','recommendation_sessions']
  loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "propriétaire" on %I for all using (auth.uid() = user_id) with check (auth.uid() = user_id)', t);
  end loop;
end $$;

alter table recommendation_events enable row level security;
create policy "propriétaire" on recommendation_events for all using (
  exists (select 1 from recommendations r where r.id = recommendation_id and r.user_id = auth.uid()));

create index on character_embeddings using hnsw (embedding vector_cosine_ops);
