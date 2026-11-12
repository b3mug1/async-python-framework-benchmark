import http from "k6/http";
import { BASE_URL, checkResponse, makeOptions } from "./config.js";

export const options = makeOptions();
const expectedDelayMs = Number(__ENV.IO_DELAY_MS || 50);

export default function () {
  const response = http.get(`${BASE_URL}/benchmark/io`);
  checkResponse(response, (res) => res.status === 200 && res.json("delay_ms") === expectedDelayMs);
}
