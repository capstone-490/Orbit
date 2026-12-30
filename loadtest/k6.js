// 50% or more AI-generated code

import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8001').replace(/\/$/, '');
const API_URL = `${BASE_URL}/api/v2`;
const SESSION_COOKIE_NAME = __ENV.V2_SESSION_COOKIE_NAME || 'orbit_v2_session';

export const options = {
    noConnectionReuse: true,

    scenarios: {
        steady: {
            executor: 'constant-arrival-rate',
            rate: 50, timeUnit: '1s', duration: '60s',
            preAllocatedVUs: 50, maxVUs: 300,
        },
        spike: {
            executor: 'ramping-arrival-rate',
            startRate: 50, timeUnit: '1s',
            startTime: '65s',
            stages: [
                {target: 150, duration: '10s'},
                {target: 50, duration: '10s'},
            ],
            preAllocatedVUs: 50, maxVUs: 300,
        },
        ramp: {
            executor: 'ramping-arrival-rate',
            startRate: 5, timeUnit: '1s',
            startTime: '90s',
            stages: [{ target: 75, duration: '60s'}],
            preAllocatedVUs: 30, maxVUs: 200,
        },
    },

    thresholds: {
        http_req_failed: ['rate<0.01'],
        checks: ['rate>0.99'],
        'http_req_duration{name:health}' : ['p(95)<1000'],
        'http_req_duration{name:tasks}' : ['p(95)<1000'],
    },
};

export function setup() {
    if (!__ENV.K6_EMAIL || !__ENV.K6_PASSWORD) {
        throw new Error('Set K6_EMAIL and K6_PASSWORD to a v2 advisor account before running k6.');
    }

    const login = http.post(
        `${API_URL}/auth/login`,
        JSON.stringify({ email: __ENV.K6_EMAIL, password: __ENV.K6_PASSWORD }),
        { headers: { 'Content-Type': 'application/json' }, tags: { name: 'login' } },
    );
    const loginSucceeded = check(login, {
        'v2 login status is 200': (r) => r.status === 200,
    });
    const sessionToken = login.cookies[SESSION_COOKIE_NAME]?.[0]?.value;
    if (!loginSucceeded || !sessionToken) {
        throw new Error(`Unable to authenticate load-test advisor (status ${login.status}).`);
    }
    return { sessionToken };
}

export default function ({ sessionToken }) {
    const health = http.get(`${BASE_URL}/health`, { tags: { name: 'health' } });
    check(health, { 'health status is 200': (r) => r.status === 200 });

    const tasks = http.get(`${API_URL}/tasks`, {
        headers: { Authorization: `Bearer ${sessionToken}` },
        tags: { name: 'tasks' },
    });
    check(tasks, {
        'v2 tasks status is 200': (r) => r.status === 200,
        'v2 tasks returns an array': (r) => {
            try {
                return Array.isArray(r.json());
            } catch {
                return false;
            }
        },
    });
}
