// Load test HTTP dasar (brief teknis 16.4).
// Pakai FakeLlmClient di server agar tidak membakar biaya LLM.
//   BASE=https://recaps.example TOKEN=<token> k6 run eval/load/k6.js
// Naikkan beban bertahap (1, 5, 10, 20 VU) dengan mengubah stages,
// catat p95 + error rate, perbaiki satu bottleneck, ulangi.
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '1m', target: 10 },
    { duration: '3m', target: 10 },
    { duration: '1m', target: 0 },
  ],
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<800'] },
};

export default function () {
  const res = http.get(`${__ENV.BASE}/api/v1/meetings`, {
    headers: { Authorization: `Bearer ${__ENV.TOKEN}` },
  });
  check(res, { 'status 200': (r) => r.status === 200 });
  sleep(1);
}
