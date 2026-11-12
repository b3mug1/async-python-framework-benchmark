import http from "k6/http";
import { BASE_URL, checkResponse, makeOptions } from "./config.js";

export const options = makeOptions();
const payload = JSON.stringify({
  request_id: "k6-request",
  metadata: { source: "benchmark", tags: ["nested", "json"] },
  items: [
    { name: "notebook", quantity: 2, unit_price: 3.75 },
    { name: "pen", quantity: 4, unit_price: 1.2 },
  ],
  options: { enabled: true, threshold: 0.75 },
});

export default function () {
  const response = http.post(`${BASE_URL}/benchmark/json`, payload, {
    headers: { "Content-Type": "application/json" },
  });
  checkResponse(response, (res) =>
    res.status === 200 &&
    res.json("request_id") === "k6-request" &&
    res.json("item_count") === 2 &&
    res.json("total_quantity") === 6 &&
    res.json("total_value") === 12.3
  );
}
