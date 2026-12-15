function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function statusBadge(status) {
  const s = (status || "").toLowerCase();
  return `<span class="badge badge-${escapeHtml(s)}">${escapeHtml(s)}</span>`;
}

function renderOrdersTable(orders) {
  if (!orders.length) {
    return "<p>No orders found for this customer.</p>";
  }
  const rows = orders.map((o) => {
    const delayedTag = o.is_delayed
      ? `<span class="badge badge-warn">Shipped &gt; 7d (${o.days_since_created}d)</span>`
      : "";
    return `
      <tr class="${o.is_delayed ? "row-delayed" : ""}">
        <td><strong>${escapeHtml(o.order_id)}</strong></td>
        <td>${escapeHtml(o.created_at.replace("T", " "))}</td>
        <td>${statusBadge(o.status)} ${delayedTag}</td>
        <td>${escapeHtml(o.courier || "-")}</td>
        <td>${escapeHtml(o.awb || "-")}</td>
        <td>${escapeHtml(o.items)}</td>
        <td>&#8377;${escapeHtml(o.total)}</td>
      </tr>
    `;
  }).join("");

  return `
    <table>
      <thead>
        <tr>
          <th>Order ID</th>
          <th>Created At (Newest First)</th>
          <th>Status</th>
          <th>Courier</th>
          <th>AWB</th>
          <th>Items</th>
          <th>Total</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function runSearch(query) {
  const container = document.getElementById("search-results");
  const trimmed = query.trim();
  if (!trimmed) {
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  const res = await fetch(`/api/search?q=${encodeURIComponent(trimmed)}`);
  const data = await res.json();
  container.classList.remove("hidden");

  if (!data.found) {
    container.innerHTML = `<p>No customer or order found matching <strong>${escapeHtml(trimmed)}</strong>.</p>`;
    return;
  }

  const repeatBadge = data.has_multiple_open_tickets
    ? `<span class="badge badge-danger">${data.open_ticket_count} Open Tickets</span>`
    : `<span class="badge badge-channel">${data.open_ticket_count} Open Ticket(s)</span>`;

  container.innerHTML = `
    <div class="customer-banner">
      <div>
        <strong>${escapeHtml(data.customer_name || "Customer")}</strong>
        &middot; Phone: <strong>${escapeHtml(data.customer_phone)}</strong>
        &middot; Matched by: <code>${escapeHtml(data.matched_by)}</code>
      </div>
      <div>${repeatBadge}</div>
    </div>
    ${renderOrdersTable(data.orders)}
  `;
}

async function loadTickets() {
  const res = await fetch("/api/tickets");
  const data = await res.json();
  document.getElementById("kpi-open-tickets").textContent = data.count;

  const list = document.getElementById("tickets-list");
  if (!data.tickets.length) {
    list.innerHTML = `<div class="card">All caught up! No open tickets remaining.</div>`;
    return;
  }

  list.innerHTML = data.tickets.map((t) => {
    const o = t.latest_order;
    const repeatBadge = t.has_multiple_open_tickets
      ? `<span class="badge badge-danger">&gt;1 Open Ticket (${t.open_ticket_count})</span>`
      : "";
    const delayBadge = o && o.is_delayed
      ? `<span class="badge badge-warn">Shipped &gt; 7d (${o.days_since_created}d)</span>`
      : "";

    const orderHtml = o
      ? `
        <strong>Latest Order:</strong>
        <button type="button" class="link-btn lookup-trigger" data-query="${escapeHtml(o.order_id)}">${escapeHtml(o.order_id)}</button>
        &middot; ${statusBadge(o.status)}
        &middot; ${escapeHtml(o.items)} (&#8377;${escapeHtml(o.total)})
        &middot; Courier: ${escapeHtml(o.courier || "-")}
        &middot; AWB: ${escapeHtml(o.awb || "-")}
        &middot; Placed: ${escapeHtml(o.created_at.slice(0, 10))}
      `
      : "<strong>Latest Order:</strong> No orders found for this phone number.";

    return `
      <article class="ticket-card" data-ticket-id="${escapeHtml(t.ticket_id)}">
        <div class="ticket-header">
          <div class="ticket-meta">
            <strong>${escapeHtml(t.ticket_id)}</strong>
            <span class="badge badge-channel">${escapeHtml(t.channel)}</span>
            <button type="button" class="link-btn lookup-trigger" data-query="${escapeHtml(t.customer_phone)}">${escapeHtml(t.customer_phone)}</button>
            ${o ? `<span>(${escapeHtml(o.customer_name)})</span>` : ""}
            ${repeatBadge}
            ${delayBadge}
          </div>
          <small>${escapeHtml(t.created_at.replace("T", " "))}</small>
        </div>
        <div class="ticket-message">"${escapeHtml(t.message)}"</div>
        <div class="latest-order-box">${orderHtml}</div>
        <div class="reply-area">
          <label for="reply-${escapeHtml(t.ticket_id)}">Suggested Reply (editable before sending)</label>
          <textarea id="reply-${escapeHtml(t.ticket_id)}">${escapeHtml(t.suggested_reply)}</textarea>
          <div class="reply-actions">
            <button type="button" class="btn btn-primary send-reply-btn" data-ticket-id="${escapeHtml(t.ticket_id)}">Send &amp; Close Ticket</button>
            <button type="button" class="btn btn-secondary copy-reply-btn" data-ticket-id="${escapeHtml(t.ticket_id)}">Copy</button>
            <span class="reply-status" id="status-${escapeHtml(t.ticket_id)}"></span>
          </div>
        </div>
      </article>
    `;
  }).join("");
}

async function loadFlags() {
  const res = await fetch("/api/flags");
  const data = await res.json();

  document.getElementById("kpi-delayed").textContent = data.counts.delayed_orders;
  document.getElementById("kpi-repeat").textContent = data.counts.repeat_ticket_customers;

  const delayedEl = document.getElementById("delayed-orders-list");
  if (!data.delayed_orders.length) {
    delayedEl.innerHTML = "<p>No delayed shipments found.</p>";
  } else {
    delayedEl.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>Order ID</th>
            <th>Customer</th>
            <th>Phone</th>
            <th>Shipped Date</th>
            <th>Age</th>
            <th>Courier / AWB</th>
          </tr>
        </thead>
        <tbody>
          ${data.delayed_orders.map((o) => `
            <tr class="row-delayed">
              <td><button type="button" class="link-btn lookup-trigger" data-query="${escapeHtml(o.order_id)}">${escapeHtml(o.order_id)}</button></td>
              <td>${escapeHtml(o.customer_name)}</td>
              <td>${escapeHtml(o.customer_phone)}</td>
              <td>${escapeHtml(o.created_at.slice(0, 10))}</td>
              <td><span class="badge badge-warn">${o.days_since_created}d</span></td>
              <td>${escapeHtml(o.courier)} / ${escapeHtml(o.awb)}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  }

  const repeatEl = document.getElementById("repeat-customers-list");
  if (!data.repeat_ticket_customers.length) {
    repeatEl.innerHTML = "<p>No customers with multiple open tickets.</p>";
  } else {
    repeatEl.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>Phone</th>
            <th>Customer</th>
            <th>Open Tickets</th>
            <th>Ticket IDs</th>
          </tr>
        </thead>
        <tbody>
          ${data.repeat_ticket_customers.map((c) => `
            <tr>
              <td><button type="button" class="link-btn lookup-trigger" data-query="${escapeHtml(c.customer_phone)}">${escapeHtml(c.customer_phone)}</button></td>
              <td>${escapeHtml(c.customer_name || "-")}</td>
              <td><span class="badge badge-danger">${c.open_ticket_count}</span></td>
              <td>${escapeHtml(c.ticket_ids)}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  }
}

document.getElementById("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runSearch(document.getElementById("search-input").value);
});

document.getElementById("clear-search").addEventListener("click", () => {
  document.getElementById("search-input").value = "";
  runSearch("");
});

document.addEventListener("click", async (e) => {
  const chip = e.target.closest(".chip, .lookup-trigger");
  if (chip) {
    const q = chip.dataset.query;
    document.getElementById("search-input").value = q;
    await runSearch(q);
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }

  const tab = e.target.closest(".tab");
  if (tab) {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    document.getElementById(`tab-${tab.dataset.tab}`).classList.add("active");
    return;
  }

  const copyBtn = e.target.closest(".copy-reply-btn");
  if (copyBtn) {
    const id = copyBtn.dataset.ticketId;
    const text = document.getElementById(`reply-${id}`).value;
    await navigator.clipboard.writeText(text);
    document.getElementById(`status-${id}`).textContent = "Copied!";
    return;
  }

  const sendBtn = e.target.closest(".send-reply-btn");
  if (sendBtn) {
    const id = sendBtn.dataset.ticketId;
    const text = document.getElementById(`reply-${id}`).value;
    const res = await fetch(`/api/tickets/${encodeURIComponent(id)}/reply`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reply_text: text, close_ticket: true }),
    });
    if (res.ok) {
      await Promise.all([loadTickets(), loadFlags()]);
    } else {
      const err = await res.json();
      document.getElementById(`status-${id}`).textContent = err.error || "Failed";
    }
  }
});

Promise.all([loadTickets(), loadFlags()]);
