import http from "k6/http";
import { BASE_URL, checkResponse, makeOptions } from "./config.js";

export const options = makeOptions();

export default function () {
  const response = http.get(`${BASE_URL}/benchmark/database`);
  checkResponse(response, (res) =>
    res.status === 200 &&
    res.json("item_id") === 42 &&
    res.json("category") === "category-02" &&
    res.json("value") === 294
  );
}
