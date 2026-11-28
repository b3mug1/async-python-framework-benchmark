import { check } from "k6";

export const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";

export function makeOptions() {
  return {
    scenarios: {
      closed_loop_vus: {
        executor: "constant-vus",
        vus: Number(__ENV.VUS || 1),
        duration: __ENV.DURATION || "60s",
        gracefulStop: __ENV.GRACEFUL_STOP || "120s",
      },
    },
    discardResponseBodies: false,
    noConnectionReuse: false,
    summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  };
}

export function checkResponse(response, valid) {
  return check(response, {
    "benchmark response is valid": () => valid(response),
  });
}
