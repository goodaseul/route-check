import unittest
from unittest.mock import MagicMock

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from sqlalchemy.pool import NullPool, QueuePool

from db.database import create_postgres_engine
from db.initialize import prepare_tables
from db.models import AdminUser, PlacesCache, RouteDistanceCache, User, ROUTECHECK_TABLES
from scripts.verify_seoul_db import PROJECT, is_seoul_project
from services.route_service import get_route_info_with_cache


class RouteCheckDatabaseTest(unittest.TestCase):
    def test_only_postgres_transaction_pooler_disables_client_pool(self):
        for port, pool_type in [(6543, NullPool), (5432, QueuePool), (5433, QueuePool)]:
            with self.subTest(port=port):
                engine = create_postgres_engine(f"postgresql+psycopg2://localhost:{port}/postgres")
                self.addCleanup(engine.dispose)
                self.assertIsInstance(engine.pool, pool_type)
                self.assertEqual(engine.get_execution_options()["schema_translate_map"], {None: "public"})

    def test_route_cache_bigint_and_sqlite_autoincrement(self):
        pk = RouteDistanceCache.__table__.c.id
        self.assertEqual(pk.type.compile(dialect=postgresql.dialect()), "BIGINT")
        self.assertEqual(pk.type.compile(dialect=sqlite.dialect()), "INTEGER")
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        prepare_tables(engine)
        with Session(engine) as session:
            for index in range(2):
                row = RouteDistanceCache(
                    origin_lat_grid=37 + index, origin_lon_grid=127, dest_lat_grid=38,
                    dest_lon_grid=128, transport_mode="car", distance_km=1, duration_minutes=2,
                )
                session.add(row)
                session.flush()
                self.assertEqual(row.id, index + 1)

    def test_model_mapping_and_sqlite_isolation(self):
        expected = {
            AdminUser: "routecheck_admins",
            User: "routecheck_users",
            PlacesCache: "routecheck_places_cache",
            RouteDistanceCache: "routecheck_route_distance_cache",
        }
        self.assertEqual({m: m.__tablename__ for m in expected}, expected)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        prepare_tables(engine)
        prepare_tables(engine)
        self.assertCountEqual(inspect(engine).get_table_names(), expected.values())
        with Session(engine) as session:
            session.add_all([
                AdminUser(username="tester", password_hash="test-only"),
                User(auth_provider="test", provider_user_id="123"),
                PlacesCache(contentid=1, title="서울", contenttypeid="12", mapx=127, mapy=37),
                RouteDistanceCache(origin_lat_grid=37, origin_lon_grid=127, dest_lat_grid=38,
                                   dest_lon_grid=128, transport_mode="car", distance_km=1,
                                   duration_minutes=2, estimated_fare=0),
            ])
            session.commit()
            for model in expected:
                self.assertEqual(session.query(model).count(), 1)
            cached = get_route_info_with_cache(session, 1, 37, 127, 2, 38, 128, "car")
            self.assertEqual(cached["source"], "cache")
            self.assertEqual(cached["duration_minutes"], 2)

    def test_postgres_startup_only_reads_four_tables(self):
        engine = MagicMock()
        engine.dialect.name = "postgresql"
        connection = engine.connect.return_value.__enter__.return_value
        prepare_tables(engine)
        connection.exec_driver_sql.assert_called_once_with("SET TRANSACTION READ ONLY")
        statements = [call.args[0] for call in connection.execute.call_args_list]
        self.assertEqual(len(statements), 4)
        for stmt, table in zip(statements, ROUTECHECK_TABLES):
            self.assertTrue(stmt.is_select)
            self.assertEqual(stmt.get_final_froms(), [table])
            self.assertEqual(list(stmt.selected_columns), list(table.columns))

    def test_missing_postgres_table_does_not_trigger_creation(self):
        engine = MagicMock()
        engine.dialect.name = "postgresql"
        connection = engine.connect.return_value.__enter__.return_value
        connection.execute.side_effect = RuntimeError("missing table")
        with self.assertRaisesRegex(RuntimeError, "missing table"):
            prepare_tables(engine)
        connection.exec_driver_sql.assert_called_once_with("SET TRANSACTION READ ONLY")

    def test_project_guard(self):
        pooler = "aws-1-ap-northeast-2.pooler.supabase.com"
        self.assertTrue(is_seoul_project(make_url(f"postgresql://postgres.{PROJECT}@{pooler}/postgres")))
        self.assertTrue(is_seoul_project(make_url(f"postgresql://postgres@db.{PROJECT}.supabase.co/postgres")))
        self.assertFalse(is_seoul_project(make_url(f"postgresql://postgres.old@{pooler}/postgres")))
        self.assertFalse(is_seoul_project(make_url(
            f"postgresql://postgres.{PROJECT}@aws-0-eu-central-1.pooler.supabase.com/postgres"
        )))
