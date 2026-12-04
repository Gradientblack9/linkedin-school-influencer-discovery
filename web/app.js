"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("search-form");
const fileInput = byId("dataset");
const reset = byId("reset-source");
const searchButton = byId("search-button");
const results = byId("results");
const summary = byId("result-summary");
const csvButton = byId("download-csv");
const jsonButton = byId("download-json");
let pendingDataset;
let lastResponse;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function link(text, href, external = false) {
  const node = element("a", "", text);
  node.href = href;
  if (external) {
    node.target = "_blank";
    node.rel = "noopener noreferrer";
  }
  return node;
}

function personRow(person, isTest, postIndex) {
  const row = element("li", "person");
  const rank = element("span", "rank", String(person.rank).padStart(2, "0"));
  rank.setAttribute("aria-label", `Rank ${person.rank}`);

  const body = element("div", "person-body");
  const name = element("h4");
  name.append(isTest ? person.name : link(person.name, person.profile_url, true));
  const metadata = [person.role, person.organization, person.location].filter(Boolean).join(" · ");
  body.append(name, element("p", "row-meta", metadata || "Profile details unavailable"));
  if (person.indicators.length) {
    body.append(element("p", "row-indicator", person.indicators.join(", ")));
  }

  const details = element("details", "person-details");
  const count = person.engagements.length;
  details.append(element("summary", "", `Why this score · ${count} ${count === 1 ? "post" : "posts"}`));
  details.append(element("p", "", person.explanation));
  if (person.evidence) {
    const evidence = element("p", "", `“${person.evidence}”`);
    if (person.evidence_post_url) {
      const index = postIndex.get(person.evidence_post_url);
      evidence.append(" ", link(`Post ${index}`, `#post-${index}`));
    }
    details.append(evidence);
  }
  if (isTest) details.append(element("p", "", `Test profile · ${person.profile_url}`));
  const sources = element("ul");
  sources.setAttribute("aria-label", "Posts this person commented on");
  for (const {post_url: url} of person.engagements) {
    const item = element("li");
    const index = postIndex.get(url);
    item.append(link(`Post ${index}`, `#post-${index}`));
    sources.append(item);
  }
  details.append(sources);
  body.append(details);

  const score = element("span", "score", person.relevance_score);
  score.setAttribute("aria-label", `Relevance score ${person.relevance_score} out of 100`);
  row.append(rank, body, score);
  return row;
}

function postRow(post, index, isTest) {
  const row = element("li", "post");
  row.id = `post-${index}`;
  const heading = element("div", "post-heading");
  const name = element("h4");
  name.append(isTest ? post.author : link(post.author, post.url, true));
  const date = element("time", "", post.date);
  date.dateTime = post.date;
  heading.append(name, date);
  const count = post.imported_comment_count;
  const expected = post.source_comment_count;
  const coverage = expected === null ? `${count} imported · source count unknown` : `${count} of ${expected} comments imported`;
  row.append(heading, element("p", "post-snippet", post.snippet), element("p", "row-meta", coverage));
  if (isTest) row.append(element("p", "post-url", post.url));
  return row;
}

function render(result) {
  const isTest = result.mode === "test";
  const postIndex = new Map(result.posts.map((post, index) => [post.url, index + 1]));
  const imported = result.posts.reduce((total, post) => total + post.imported_comment_count, 0);
  const anyIncomplete = result.posts.some((post) =>
    post.source_comment_count !== null && post.source_comment_count > post.imported_comment_count);
  const anyUnknown = result.posts.some((post) => post.source_comment_count === null);
  const coverage = anyIncomplete ? "Some comments are missing" :
    anyUnknown ? "Source count unavailable" : "All listed comments imported";
  byId("dataset-status").textContent = isTest ? "Test dataset" : "Authorized import";
  summary.textContent = `“${result.phrase}” · ${result.source}`;
  byId("totals").hidden = false;
  byId("post-count").textContent = result.posts.length;
  byId("matching-count").textContent = `${result.match_count} total ${result.match_count === 1 ? "match" : "matches"} in dataset`;
  byId("comment-count").textContent = imported;
  byId("coverage").textContent = result.posts.length ? coverage : "No matching posts";
  byId("people-count").textContent = result.people.length;
  const people = document.createDocumentFragment();
  for (const person of result.people) people.append(personRow(person, isTest, postIndex));
  byId("people").replaceChildren(people);
  byId("posts").replaceChildren(...result.posts.map((post, index) => postRow(post, index + 1, isTest)));
  byId("empty-people").hidden = result.people.length > 0;
  byId("empty-posts").hidden = result.posts.length > 0;
}

function showError(message) {
  const error = byId("error");
  error.textContent = message;
  error.hidden = !message;
}

async function search() {
  if (searchButton.disabled) return;
  const phrase = byId("phrase").value;
  showError("");
  searchButton.disabled = reset.disabled = fileInput.disabled = csvButton.disabled = jsonButton.disabled = true;
  searchButton.textContent = "Running…";
  results.setAttribute("aria-busy", "true");
  summary.textContent = "Searching posts and ranking commenters…";
  try {
    const response = await fetch("/api/discover", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({phrase, dataset: pendingDataset}),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "The search could not be completed.");
    render(payload.result);
    lastResponse = payload;
  } catch (error) {
    showError(error.message);
    summary.textContent = lastResponse
      ? `Last successful search · “${lastResponse.result.phrase}” · ${lastResponse.result.source}`
      : "Search could not be completed.";
  } finally {
    searchButton.disabled = reset.disabled = fileInput.disabled = false;
    csvButton.disabled = jsonButton.disabled = !lastResponse;
    searchButton.textContent = "Search";
    results.setAttribute("aria-busy", "false");
  }
}

function download(contents, extension, mediaType) {
  const url = URL.createObjectURL(new Blob([contents], {type: mediaType}));
  const anchor = element("a");
  anchor.download = `school-discovery-${lastResponse.result.mode}.${extension}`;
  anchor.href = url;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  search();
});
fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  try {
    if (file.size > 5 * 1024 * 1024) throw new Error("Choose a JSON file smaller than 5 MB.");
    const dataset = JSON.parse(await file.text());
    pendingDataset = dataset;
    byId("input-source").textContent = file.name;
    reset.hidden = false;
    search();
  } catch (error) {
    showError(error instanceof SyntaxError ? "The selected file contains invalid JSON." : error.message);
  } finally {
    fileInput.value = "";
  }
});
reset.addEventListener("click", () => {
  pendingDataset = undefined;
  byId("input-source").textContent = "Using the bundled test dataset";
  reset.hidden = true;
  search();
});
csvButton.addEventListener("click", () => download("\uFEFF" + lastResponse.csv, "csv", "text/csv;charset=utf-8"));
jsonButton.addEventListener("click", () =>
  download(JSON.stringify(lastResponse.result, null, 2), "json", "application/json"));
search();
