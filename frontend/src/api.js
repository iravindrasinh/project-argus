export async function request(path, method = "GET", data) {
  const options = { method };
  if (data instanceof FormData) {
    options.body = data;
  } else if (data !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch("/api" + path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const detail = error.detail;
    if (typeof detail === "string") throw new Error(detail);
    throw new Error(detail?.[0]?.msg || "Request failed. Please try again.");
  }
  return response.json();
}

const currency = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2,
});
export const money = amount => currency.format(amount);

const timeZone = "Asia/Kolkata";
const fullDate = new Intl.DateTimeFormat("en-GB", {
  timeZone, day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});
const shortDate = new Intl.DateTimeFormat("en-GB", {
  timeZone, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
});
export const dateTime = value => fullDate.format(new Date(value)) + " IST";
export const shortTime = value => shortDate.format(new Date(value));

export function band(score) {
  if (score >= 70) return "High";
  if (score >= 50) return "Medium";
  return "Low";
}

export function download(name, text, type) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([text], { type }));
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
