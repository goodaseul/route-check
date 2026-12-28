-- 승인 대기 초안. 자동 실행 대상이 아니다.
-- 적용 직전 대상 프로젝트와 아래 네 테이블의 현재 ACL을 재확인한다.
BEGIN;
SET LOCAL lock_timeout = '3s';

REVOKE TRUNCATE ON TABLE
    public.routecheck_admins,
    public.routecheck_users,
    public.routecheck_places_cache,
    public.routecheck_route_distance_cache
FROM anon, authenticated, PUBLIC RESTRICT;

-- 상속 권한이 남아 있으면 다른 역할을 변경하지 않고 전체 작업을 중단한다.
DO $$
DECLARE
    target regclass;
BEGIN
    FOREACH target IN ARRAY ARRAY[
        'public.routecheck_admins'::regclass,
        'public.routecheck_users'::regclass,
        'public.routecheck_places_cache'::regclass,
        'public.routecheck_route_distance_cache'::regclass
    ] LOOP
        IF has_table_privilege('anon', target, 'TRUNCATE')
           OR has_table_privilege('authenticated', target, 'TRUNCATE') THEN
            RAISE EXCEPTION 'TRUNCATE privilege still effective on %', target;
        END IF;
    END LOOP;
END;
$$;

COMMIT;
