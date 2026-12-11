CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE users (
    id CHAR(32) NOT NULL, 
    openid VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL, 
    unionid VARCHAR(128), 
    nickname VARCHAR(64), 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    PRIMARY KEY (id), 
    UNIQUE (openid)
)ENGINE=InnoDB CHARSET=utf8mb4;

INSERT INTO alembic_version (version_num) VALUES ('0001');

-- Running upgrade 0001 -> 0002

CREATE TABLE session_tokens (
    digest VARCHAR(64) NOT NULL, 
    user_id CHAR(32) NOT NULL, 
    expires_at DATETIME(6) NOT NULL, 
    PRIMARY KEY (digest), 
    FOREIGN KEY(user_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_session_tokens_user_id ON session_tokens (user_id);

CREATE INDEX ix_session_tokens_expires_at ON session_tokens (expires_at);

CREATE TABLE families (
    id CHAR(32) NOT NULL, 
    name VARCHAR(60) NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    dissolved_at DATETIME(6), 
    PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE family_members (
    id CHAR(32) NOT NULL, 
    family_id CHAR(32) NOT NULL, 
    user_id CHAR(32) NOT NULL, 
    joined_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    left_at DATETIME(6), 
    active_user_id CHAR(32) GENERATED ALWAYS AS (CASE WHEN left_at IS NULL THEN user_id ELSE NULL END) STORED, 
    PRIMARY KEY (id), 
    FOREIGN KEY(family_id) REFERENCES families (id), 
    FOREIGN KEY(user_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE UNIQUE INDEX uq_member_active_user ON family_members (active_user_id);

CREATE INDEX ix_member_family_left ON family_members (family_id, left_at);

CREATE TABLE invites (
    token VARCHAR(25) NOT NULL, 
    code VARCHAR(6) NOT NULL, 
    family_id CHAR(32) NOT NULL, 
    creator_id CHAR(32) NOT NULL, 
    expires_at DATETIME(6) NOT NULL, 
    max_uses INTEGER NOT NULL, 
    used_count INTEGER NOT NULL, 
    revoked_at DATETIME(6), 
    PRIMARY KEY (token), 
    UNIQUE (code), 
    FOREIGN KEY(family_id) REFERENCES families (id), 
    FOREIGN KEY(creator_id) REFERENCES family_members (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_invites_family_id ON invites (family_id);

CREATE INDEX ix_invites_creator_id ON invites (creator_id);

CREATE TABLE invite_rates (
    user_id CHAR(32) NOT NULL, 
    window_started_at DATETIME(6) NOT NULL, 
    attempts INTEGER NOT NULL, 
    PRIMARY KEY (user_id), 
    FOREIGN KEY(user_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';

-- Running upgrade 0002 -> 0003

CREATE TABLE media (
    id CHAR(32) NOT NULL, 
    family_id CHAR(32) NOT NULL, 
    uploader_id CHAR(32) NOT NULL, 
    content_type VARCHAR(40) NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    deleted_at DATETIME(6), 
    PRIMARY KEY (id), 
    FOREIGN KEY(family_id) REFERENCES families (id), 
    FOREIGN KEY(uploader_id) REFERENCES family_members (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_media_family_id ON media (family_id);

CREATE TABLE dishes (
    id CHAR(32) NOT NULL, 
    family_id CHAR(32) NOT NULL, 
    author_id CHAR(32) NOT NULL, 
    published_number INTEGER, 
    latest_number INTEGER NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    deleted_at DATETIME(6), 
    PRIMARY KEY (id), 
    FOREIGN KEY(family_id) REFERENCES families (id), 
    FOREIGN KEY(author_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_dishes_family_id ON dishes (family_id);

CREATE TABLE dish_versions (
    id CHAR(32) NOT NULL, 
    dish_id CHAR(32) NOT NULL, 
    number INTEGER NOT NULL, 
    name VARCHAR(60) NOT NULL, 
    category VARCHAR(24) NOT NULL, 
    description TEXT NOT NULL, 
    douyin_url VARCHAR(1024), 
    status VARCHAR(16) NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    PRIMARY KEY (id), 
    UNIQUE (dish_id, number), 
    FOREIGN KEY(dish_id) REFERENCES dishes (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE TABLE dish_images (
    version_id CHAR(32) NOT NULL, 
    media_id CHAR(32) NOT NULL, 
    position INTEGER NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    trace_id VARCHAR(128) COLLATE utf8mb4_0900_bin, 
    PRIMARY KEY (version_id, media_id), 
    FOREIGN KEY(version_id) REFERENCES dish_versions (id), 
    FOREIGN KEY(media_id) REFERENCES media (id), 
    UNIQUE (trace_id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_dish_images_media_id ON dish_images (media_id);

CREATE TABLE jobs (
    id CHAR(32) NOT NULL, 
    kind VARCHAR(24) NOT NULL, 
    target_id CHAR(32) NOT NULL, 
    state VARCHAR(16) NOT NULL, 
    attempts INTEGER NOT NULL, 
    available_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    claimed_at DATETIME(6), 
    error_code VARCHAR(64), 
    PRIMARY KEY (id), 
    UNIQUE (kind, target_id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_jobs_poll ON jobs (state, available_at);

UPDATE alembic_version SET version_num='0003' WHERE alembic_version.version_num = '0002';

-- Running upgrade 0003 -> 0004

CREATE TABLE orders (
    id CHAR(32) NOT NULL, 
    family_id CHAR(32) NOT NULL, 
    sender_id CHAR(32) NOT NULL, 
    receiver_id CHAR(32) NOT NULL, 
    idempotency_key VARCHAR(100) COLLATE utf8mb4_0900_bin NOT NULL, 
    request_digest VARCHAR(64) NOT NULL, 
    state VARCHAR(16) NOT NULL, 
    note TEXT NOT NULL, 
    items JSON NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    viewed_at DATETIME(6), 
    PRIMARY KEY (id), 
    UNIQUE (sender_id, idempotency_key), 
    FOREIGN KEY(family_id) REFERENCES families (id), 
    FOREIGN KEY(sender_id) REFERENCES family_members (id), 
    FOREIGN KEY(receiver_id) REFERENCES family_members (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_orders_family_id ON orders (family_id);

CREATE INDEX ix_orders_receiver_state ON orders (receiver_id, state);

CREATE TABLE order_events (
    id CHAR(32) NOT NULL, 
    order_id CHAR(32) NOT NULL, 
    actor_id CHAR(32) NOT NULL, 
    kind VARCHAR(16) NOT NULL, 
    note TEXT NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    PRIMARY KEY (id), 
    FOREIGN KEY(order_id) REFERENCES orders (id), 
    FOREIGN KEY(actor_id) REFERENCES family_members (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_order_events_order_id ON order_events (order_id);

CREATE TABLE notifications (
    id CHAR(32) NOT NULL, 
    member_id CHAR(32) NOT NULL, 
    order_id CHAR(32) NOT NULL, 
    kind VARCHAR(16) NOT NULL, 
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    read_at DATETIME(6), 
    PRIMARY KEY (id), 
    FOREIGN KEY(member_id) REFERENCES family_members (id), 
    FOREIGN KEY(order_id) REFERENCES orders (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_notifications_member_read ON notifications (member_id, read_at);

CREATE TABLE order_images (
    order_id CHAR(32) NOT NULL, 
    media_id CHAR(32) NOT NULL, 
    PRIMARY KEY (order_id, media_id), 
    FOREIGN KEY(order_id) REFERENCES orders (id), 
    FOREIGN KEY(media_id) REFERENCES media (id)
)ENGINE=InnoDB CHARSET=utf8mb4;

CREATE INDEX ix_order_images_media_id ON order_images (media_id);

UPDATE alembic_version SET version_num='0004' WHERE alembic_version.version_num = '0003';

-- Running upgrade 0004 -> 0005

CREATE TABLE review_receipts (
    trace_id VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL, 
    passed BOOL NOT NULL, 
    received_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6), 
    PRIMARY KEY (trace_id)
)ENGINE=InnoDB CHARSET=utf8mb4;

UPDATE alembic_version SET version_num='0005' WHERE alembic_version.version_num = '0004';

-- Running upgrade 0005 -> 0006

ALTER TABLE media ADD COLUMN orphaned_at DATETIME(6);

ALTER TABLE media ADD COLUMN purged_at DATETIME(6);

UPDATE alembic_version SET version_num='0006' WHERE alembic_version.version_num = '0005';

-- Running upgrade 0006 -> 0007

ALTER TABLE dish_versions ADD COLUMN tags JSON NOT NULL DEFAULT (JSON_ARRAY());

UPDATE alembic_version SET version_num='0007' WHERE alembic_version.version_num = '0006';

