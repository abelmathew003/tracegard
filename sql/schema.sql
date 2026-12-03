-- TraceGuard Behavioral Intelligence Platform - Supabase PostgreSQL Schema
-- Keeps raw behavioural events strictly separated from extracted ML feature tables.
-- Privacy-by-design: keyboard_events contains zero key values, key codes, or typed text.

CREATE TABLE IF NOT EXISTS public.sessions (
    session_id TEXT PRIMARY KEY,
    participant_id TEXT NOT NULL,
    session_type TEXT NOT NULL CHECK (session_type IN ('HUMAN_COLLECTION', 'AUTOMATED_BOT')),
    session_label TEXT NOT NULL CHECK (session_label IN ('HUMAN', 'BOT')),
    simulation_type TEXT,
    data_origin TEXT NOT NULL DEFAULT 'REAL_HUMAN' CHECK (data_origin IN ('REAL_HUMAN', 'SCRIPTED_BOT', 'SYNTHETIC')),
    consent_given BOOLEAN NOT NULL DEFAULT FALSE,
    age_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    start_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    end_time TIMESTAMPTZ,
    duration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    completion_status TEXT NOT NULL DEFAULT 'IN_PROGRESS' CHECK (completion_status IN ('IN_PROGRESS', 'COMPLETED', 'INCOMPLETE', 'WITHDRAWN')),
    mouse_event_count INTEGER NOT NULL DEFAULT 0,
    click_count INTEGER NOT NULL DEFAULT 0,
    keyboard_event_count INTEGER NOT NULL DEFAULT 0,
    scroll_event_count INTEGER NOT NULL DEFAULT 0,
    browser_event_count INTEGER NOT NULL DEFAULT 0,
    total_interactions INTEGER NOT NULL DEFAULT 0,
    quality_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (quality_status IN ('PENDING', 'VALID', 'LOW_QUALITY', 'INVALID')),
    quality_warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sessions_label ON public.sessions (session_label);
CREATE INDEX IF NOT EXISTS idx_sessions_type ON public.sessions (session_type);
CREATE INDEX IF NOT EXISTS idx_sessions_status ON public.sessions (completion_status);
CREATE INDEX IF NOT EXISTS idx_sessions_created_at ON public.sessions (created_at DESC);

CREATE TABLE IF NOT EXISTS public.mouse_events (
    event_id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES public.sessions(session_id) ON DELETE CASCADE,
    task_id TEXT,
    timestamp DOUBLE PRECISION NOT NULL,
    time_diff DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    x_position DOUBLE PRECISION NOT NULL,
    y_position DOUBLE PRECISION NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('mousemove', 'mousedown', 'mouseup', 'click', 'wheel')),
    movement_distance DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    speed DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    acceleration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    jerk DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    direction DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    curvature DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    click_interval DOUBLE PRECISION,
    scroll_delta_y DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mouse_events_session_ts ON public.mouse_events (session_id, timestamp);

CREATE TABLE IF NOT EXISTS public.keyboard_events (
    event_id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES public.sessions(session_id) ON DELETE CASCADE,
    task_id TEXT,
    timestamp DOUBLE PRECISION NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('keydown', 'keyup')),
    key_hold_duration DOUBLE PRECISION,
    key_interval DOUBLE PRECISION,
    pause_duration DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_keyboard_events_session_ts ON public.keyboard_events (session_id, timestamp);

CREATE TABLE IF NOT EXISTS public.browser_events (
    event_id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES public.sessions(session_id) ON DELETE CASCADE,
    task_id TEXT,
    timestamp DOUBLE PRECISION NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('button_click', 'navigation', 'scroll', 'form_interaction', 'task_start', 'task_complete')),
    element_type TEXT NOT NULL,
    scroll_distance DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    scroll_speed DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    click_interval DOUBLE PRECISION,
    interaction_duration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    sequence_index INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_browser_events_session_ts ON public.browser_events (session_id, timestamp);

CREATE TABLE IF NOT EXISTS public.extracted_features (
    session_id TEXT PRIMARY KEY REFERENCES public.sessions(session_id) ON DELETE CASCADE,
    average_speed DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    maximum_speed DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    speed_std DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_acceleration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_jerk DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_curvature DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_click_interval DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_key_hold_duration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_typing_interval DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    typing_speed_cpm DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_pause_duration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    typing_rhythm_std DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    scroll_frequency DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    average_scroll_speed DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    session_duration DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    mouse_event_count INTEGER NOT NULL DEFAULT 0,
    click_count INTEGER NOT NULL DEFAULT 0,
    keyboard_event_count INTEGER NOT NULL DEFAULT 0,
    browser_event_count INTEGER NOT NULL DEFAULT 0,
    scroll_event_count INTEGER NOT NULL DEFAULT 0,
    total_interactions INTEGER NOT NULL DEFAULT 0,
    simulation_type TEXT,
    data_origin TEXT NOT NULL DEFAULT 'REAL_HUMAN',
    quality_status TEXT NOT NULL DEFAULT 'VALID',
    quality_warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    label TEXT NOT NULL CHECK (label IN ('HUMAN', 'BOT')),
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_extracted_features_label ON public.extracted_features (label);

CREATE TABLE IF NOT EXISTS public.bot_simulation_runs (
    run_id TEXT PRIMARY KEY,
    simulation_type TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')),
    session_id TEXT REFERENCES public.sessions(session_id) ON DELETE SET NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT
);

-- Enable Row Level Security (backend uses service_role key; public anon access is restricted)
ALTER TABLE public.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mouse_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.keyboard_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.browser_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extracted_features ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.bot_simulation_runs ENABLE ROW LEVEL SECURITY;

-- Grant explicit privileges to service_role (used by FastAPI backend) and revoke public anon access
GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;

