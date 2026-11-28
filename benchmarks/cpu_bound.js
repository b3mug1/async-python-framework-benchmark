import http from "k6/http";
import { BASE_URL, checkResponse, makeOptions } from "./config.js";

export const options = makeOptions();
const expectedIterations = Number(__ENV.CPU_ITERATIONS || 250000);
const expectedDigest = __ENV.CPU_DIGEST;

export default function () {
  const response = http.get(`${BASE_URL}/benchmark/cpu`, { timeout: "120s" });
  checkResponse(response, (res) =>
    res.status === 200 &&
    res.json("iterations") === expectedIterations &&
    res.json("digest") === expectedDigest
  );
}
