import http from "k6/http";
import { BASE_URL, checkResponse, makeOptions } from "./config.js";

export const options = makeOptions();

export default function () {
  const response = http.get(`${BASE_URL}/benchmark/http`);
  checkResponse(response, (res) =>
    res.status === 200 &&
    res.json("message") === "benchmark" &&
    res.json("version") === 1 &&
    res.json("items").length === 3
  );
}
