(function () {
  "use strict";

  const page = document.body.dataset.page || "";
  const API_BASE = window.WME_API_BASE || (
    window.location.port === "5500" || window.location.port === "5501"
      ? "http://" + window.location.hostname + ":5000"
      : ""
  );
  const entities = {
    users: {
      label: "User",
      plural: "Users",
      endpoint: "/api/users",
      fields: [
        { key: "name", label: "Full name", required: true },
        { key: "email", label: "Email address", type: "email", required: true },
        { key: "role", label: "Role", type: "select", options: ["Administrator", "Manager", "Editor", "Viewer"], required: true },
        { key: "status", label: "Status", type: "select", options: ["Active", "Inactive"], required: true }
      ],
      columns: [
        { key: "name", label: "USER", primary: true },
        { key: "email", label: "EMAIL" },
        { key: "role", label: "ROLE" },
        { key: "status", label: "STATUS", badge: true },
        { key: "created_at", label: "JOINED", date: true }
      ],
      filters: [{ key: "status", label: "All statuses", options: ["Active", "Inactive"] }]
    },
    employees: {
      label: "Employee",
      plural: "Employees",
      endpoint: "/api/employees",
      fields: [
        { key: "name", label: "Full name", required: true },
        { key: "department", label: "Department", type: "select", options: ["Operations", "Technology", "Finance", "Customer Success", "People", "Marketing"], required: true },
        { key: "email", label: "Email address", type: "email", required: true },
        { key: "phone", label: "Contact number", required: true },
        { key: "status", label: "Status", type: "select", options: ["Active", "Inactive"], required: true }
      ],
      columns: [
        { key: "name", label: "EMPLOYEE", primary: true },
        { key: "employee_code", label: "EMPLOYEE ID" },
        { key: "department", label: "DEPARTMENT" },
        { key: "email", label: "EMAIL" },
        { key: "phone", label: "CONTACT" },
        { key: "status", label: "STATUS", badge: true }
      ],
      filters: [{ key: "status", label: "All statuses", options: ["Active", "Inactive"] }]
    },
    services: {
      label: "Service",
      plural: "Services",
      endpoint: "/api/services",
      fields: [
        { key: "name", label: "Service name", required: true },
        { key: "category", label: "Category", type: "select", options: ["Operations", "Technology", "Finance", "Customer Success", "Consulting", "People", "Marketing"], required: true },
        { key: "description", label: "Description", type: "textarea", required: true, maxLength: 1000 },
        { key: "price", label: "Price", type: "number", min: "0", step: "0.01", required: true },
        { key: "status", label: "Status", type: "select", options: ["Active", "Inactive"], required: true }
      ],
      columns: [
        { key: "name", label: "SERVICE", primary: true },
        { key: "category", label: "CATEGORY" },
        { key: "description", label: "DESCRIPTION", truncate: true },
        { key: "price", label: "PRICE", currency: true },
        { key: "status", label: "STATUS", badge: true }
      ],
      filters: [{ key: "status", label: "All statuses", options: ["Active", "Inactive"] }]
    },
    tasks: {
      label: "Task",
      plural: "Tasks",
      endpoint: "/api/tasks",
      fields: [
        { key: "title", label: "Task title", required: true, maxLength: 240 },
        { key: "employee_id", label: "Assign to", type: "employee", required: true },
        { key: "priority", label: "Priority", type: "select", options: ["High", "Medium", "Low"], required: true },
        { key: "due_date", label: "Due date", type: "date", required: true },
        { key: "status", label: "Status", type: "select", options: ["Pending", "In progress", "Completed"], required: true }
      ],
      columns: [
        { key: "title", label: "TASK", primary: true },
        { key: "employee_name", label: "ASSIGNEE" },
        { key: "priority", label: "PRIORITY", priority: true },
        { key: "due_date", label: "DUE DATE", date: true },
        { key: "status", label: "STATUS", badge: true }
      ],
      filters: [{ key: "status", label: "All statuses", options: ["Pending", "In progress", "Completed"] }]
    }
  };

  let csrfToken = "";
  let currentAdmin = null;
  let currentSettings = null;
  let records = {};
  let employees = [];
  let charts = {};
  let searchTimer = null;

  class APIError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "APIError";
      this.status = status;
    }
  }

  async function apiRequest(path, options) {
    const requestOptions = Object.assign({ method: "GET" }, options || {});
    requestOptions.headers = Object.assign({}, requestOptions.headers || {});
    requestOptions.credentials = "include";
    if (requestOptions.body && typeof requestOptions.body !== "string") {
      requestOptions.headers["Content-Type"] = "application/json";
      requestOptions.body = JSON.stringify(requestOptions.body);
    }
    if (requestOptions.method !== "GET" && requestOptions.method !== "HEAD" && csrfToken) {
      requestOptions.headers["X-CSRF-Token"] = csrfToken;
    }
    let response;
    try {
      response = await fetch(API_BASE + path, requestOptions);
    } catch (error) {
      throw new APIError("Cannot reach Flask. Start the backend and check its URL.", 0);
    }
    let payload;
    try {
      payload = await response.json();
    } catch (error) {
      throw new APIError("The server returned an invalid response.", response.status);
    }
    if (!response.ok || payload.success === false) {
      throw new APIError(payload.error || "The request could not be completed.", response.status);
    }
    return payload;
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function initials(value) {
    return String(value || "").trim().split(/\s+/).slice(0, 2)
      .map(function (part) { return part.charAt(0); }).join("").toUpperCase() || "WM";
  }

  function showToast(message, kind) {
    let container = document.querySelector(".toast-container");
    if (!container) {
      container = document.createElement("div");
      container.className = "toast-container position-fixed bottom-0 end-0 p-3";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = "toast align-items-center text-bg-" + (kind || "success") + " border-0";
    toast.setAttribute("role", "status");
    toast.innerHTML = '<div class="d-flex"><div class="toast-body">' + escapeHtml(message) +
      '</div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>';
    container.appendChild(toast);
    if (window.bootstrap) {
      const instance = new bootstrap.Toast(toast, { delay: 3500 });
      toast.addEventListener("hidden.bs.toast", function () { toast.remove(); });
      instance.show();
    } else {
      window.alert(message);
      toast.remove();
    }
  }

  function showLoginError(message) {
    const alertBox = document.getElementById("login-alert");
    if (!alertBox) {
      showToast(message, "danger");
      return;
    }
    alertBox.textContent = message;
    alertBox.classList.remove("d-none");
  }

  function handlePageError(error) {
    console.error("Management request failed:", error);
    if (error.status === 401 && page !== "login") {
      window.location.replace("login.html");
      return;
    }
    showToast(error.message || "The request failed.", "danger");
  }

  function setProfile(admin, settings) {
    const profile = settings && settings.profile ? settings.profile : admin;
    if (!profile) return;
    document.querySelectorAll("[data-profile-name]").forEach(function (element) {
      element.textContent = profile.name || "Administrator";
    });
    document.querySelectorAll("[data-profile-email]").forEach(function (element) {
      element.textContent = profile.email || "";
    });
    document.querySelectorAll("[data-profile-initials]").forEach(function (element) {
      element.textContent = initials(profile.name);
    });
  }

  async function initializeSession() {
    if (page === "login") {
      const csrf = await apiRequest("/api/auth/csrf");
      csrfToken = csrf.data.csrf_token;
      return true;
    }
    const response = await apiRequest("/api/auth/me");
    currentAdmin = response.data.admin;
    csrfToken = response.data.csrf_token;
    setProfile(currentAdmin);
    return true;
  }

  function initLogin() {
    const form = document.getElementById("login-form");
    const email = document.getElementById("login-email");
    const password = document.getElementById("login-password");
    const remember = document.getElementById("remember-me");
    const alertBox = document.getElementById("login-alert");
    const toggle = document.querySelector("[data-password-toggle]");
    const submitButton = form.querySelector('[type="submit"]');
    submitButton.disabled = !csrfToken;

    if (toggle) toggle.addEventListener("click", function () {
      const show = password.type === "password";
      password.type = show ? "text" : "password";
      toggle.innerHTML = '<i class="bi bi-eye' + (show ? "-slash" : "") + '"></i>';
      toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      alertBox.classList.add("d-none");
      if (!email.value.trim() || !password.value) {
        showLoginError("Enter your email address and password to continue.");
        return;
      }
      if (!email.checkValidity()) {
        showLoginError("Enter a valid email address.");
        email.focus();
        return;
      }
      submitButton.disabled = true;
      try {
        const response = await apiRequest("/api/auth/login", {
          method: "POST",
          body: { email: email.value.trim(), password: password.value, remember: remember.checked }
        });
        csrfToken = response.data.csrf_token;
        window.location.assign("dashboard.html");
      } catch (error) {
        showLoginError(error.message);
      } finally {
        submitButton.disabled = false;
      }
    });
  }

  async function logout() {
    try {
      await apiRequest("/api/auth/logout", { method: "POST", body: {} });
      window.location.assign("login.html");
    } catch (error) {
      handlePageError(error);
    }
  }

  function initShell() {
    document.querySelectorAll("[data-logout]").forEach(function (button) {
      button.addEventListener("click", function (event) {
        event.preventDefault();
        logout();
      });
    });
    const sidebar = document.querySelector(".app-sidebar");
    const overlay = document.querySelector(".app-overlay");
    const toggle = document.querySelector("[data-sidebar-toggle]");
    if (toggle && sidebar && overlay) toggle.addEventListener("click", function () {
      sidebar.classList.toggle("sidebar-open");
      overlay.classList.toggle("show");
    });
    if (overlay && sidebar) overlay.addEventListener("click", function () {
      sidebar.classList.remove("sidebar-open");
      overlay.classList.remove("show");
    });

    const globalSearch = document.querySelector("[data-global-search]");
    if (globalSearch) globalSearch.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" || !globalSearch.value.trim()) return;
      const target = document.querySelector("[data-table-search]");
      if (target) {
        target.value = globalSearch.value.trim();
        target.dispatchEvent(new Event("input", { bubbles: true }));
      } else {
        window.location.assign("users.html?search=" + encodeURIComponent(globalSearch.value.trim()));
      }
    });
    document.querySelectorAll(".topbar-actions .icon-button:not([data-sidebar-toggle])").forEach(function (button) {
      button.addEventListener("click", function () {
        showToast("Manage notification preferences in Workspace Settings.", "primary");
      });
    });
  }

  function formatDate(value) {
    if (!value) return "—";
    const parsed = new Date(value.length === 10 ? value + "T00:00:00" : value);
    if (Number.isNaN(parsed.getTime())) return escapeHtml(value);
    return parsed.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  }

  function statusClass(status) {
    return "status-" + String(status || "").toLowerCase().replace(/\s+/g, "-");
  }

  function renderTable(entity, rows) {
    const config = entities[entity];
    const tbody = document.querySelector("[data-table-body]");
    if (!tbody) return;
    const html = rows.map(function (item) {
      const cells = config.columns.map(function (column) {
        const value = item[column.key];
        if (column.primary) {
          return '<td><div class="table-identity"><span class="mini-avatar">' +
            escapeHtml(initials(item.name || item.title)) +
            '</span><span class="table-primary-name">' + escapeHtml(value) +
            (entity === "users" ? '<span class="table-secondary">' + escapeHtml(item.email) + "</span>" : "") +
            "</span></div></td>";
        }
        if (column.date) return "<td>" + formatDate(value) + "</td>";
        if (column.badge) return '<td><span class="status-badge ' + statusClass(value) + '">' + escapeHtml(value) + "</span></td>";
        if (column.priority) return '<td><span class="priority-badge priority-' + escapeHtml(String(value).toLowerCase()) + '">' + escapeHtml(value) + "</span></td>";
        if (column.truncate) return '<td class="text-truncate-cell" title="' + escapeHtml(value) + '">' + escapeHtml(value) + "</td>";
        if (column.currency) {
          const amount = Number(value);
          const formatted = Number.isFinite(amount) ? new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" }).format(amount) : "—";
          return "<td>" + escapeHtml(formatted) + "</td>";
        }
        return "<td>" + escapeHtml(value == null || value === "" ? "—" : value) + "</td>";
      }).join("");
      return "<tr>" + cells +
        '<td><div class="row-actions"><button class="row-action" type="button" data-edit="' + escapeHtml(item.id) +
        '" aria-label="Edit ' + escapeHtml(config.label) + '" title="Edit"><i class="bi bi-pencil"></i></button>' +
        '<button class="row-action delete" type="button" data-delete="' + escapeHtml(item.id) +
        '" aria-label="Delete ' + escapeHtml(config.label) + '" title="Delete"><i class="bi bi-trash3"></i></button></div></td></tr>';
    }).join("");
    tbody.innerHTML = html || '<tr><td class="empty-state" colspan="' + (config.columns.length + 1) +
      '"><i class="bi bi-search me-2"></i>No ' + escapeHtml(config.plural.toLowerCase()) + " found.</td></tr>";
    const count = document.querySelector("[data-result-count]");
    if (count) count.textContent = rows.length + " " + config.plural.toLowerCase() + " found";
    tbody.querySelectorAll("[data-edit]").forEach(function (button) {
      button.addEventListener("click", function () { openEntityModal(entity, button.dataset.edit); });
    });
    tbody.querySelectorAll("[data-delete]").forEach(function (button) {
      button.addEventListener("click", function () { deleteEntity(entity, button.dataset.delete); });
    });
  }

  function buildField(field, value) {
    const id = "field-" + field.key;
    let control;
    if (field.type === "select" || field.type === "employee") {
      const options = field.type === "employee"
        ? employees.map(function (employee) {
          return { value: employee.id, text: employee.name + " · EMP-" + String(employee.id).padStart(4, "0") };
        })
        : field.options.map(function (option) { return { value: option, text: option }; });
      control = '<select class="form-select" id="' + id + '" name="' + field.key + '"' +
        (field.required ? " required" : "") + '><option value="">Select ' +
        escapeHtml(field.label.toLowerCase()) + "</option>" +
        options.map(function (option) {
          return '<option value="' + escapeHtml(option.value) + '"' +
            (String(option.value) === String(value) ? " selected" : "") + ">" +
            escapeHtml(option.text) + "</option>";
        }).join("") + "</select>";
    } else if (field.type === "textarea") {
      control = '<textarea class="form-control" id="' + id + '" name="' + field.key + '" rows="3"' +
        (field.required ? " required" : "") + (field.maxLength ? ' maxlength="' + field.maxLength + '"' : "") +
        ">" + escapeHtml(value || "") + "</textarea>";
    } else {
      control = '<input class="form-control" id="' + id + '" name="' + field.key + '" type="' +
        escapeHtml(field.type || "text") + '" value="' + escapeHtml(value == null ? "" : value) + '"' +
        (field.min ? ' min="' + field.min + '"' : "") +
        (field.step ? ' step="' + field.step + '"' : "") +
        (field.maxLength ? ' maxlength="' + field.maxLength + '"' : "") +
        (field.required ? " required" : "") + ">";
    }
    return '<div class="' + (field.type === "textarea" ? "modal-field-full" : "") + '">' +
      '<label class="form-label" for="' + id + '">' + escapeHtml(field.label) + "</label>" + control + "</div>";
  }

  function openEntityModal(entity, id) {
    const config = entities[entity];
    const record = id ? (records[entity] || []).find(function (item) { return String(item.id) === String(id); }) : null;
    if (id && !record) {
      showToast("That record is no longer available. Refresh the list and try again.", "warning");
      return;
    }
    const modalElement = document.getElementById("entity-modal");
    document.getElementById("entity-modal-title").textContent = (record ? "Edit " : "Add ") + config.label.toLowerCase();
    document.getElementById("entity-form-fields").innerHTML = config.fields.map(function (field) {
      return buildField(field, record ? record[field.key] : (field.key === "due_date" ? new Date().toISOString().slice(0, 10) : ""));
    }).join("");
    document.getElementById("entity-record-id").value = id || "";
    bootstrap.Modal.getOrCreateInstance(modalElement).show();
    window.setTimeout(function () {
      const first = modalElement.querySelector("input,select,textarea");
      if (first) first.focus();
    }, 180);
  }

  async function fetchEntity(entity) {
    const config = entities[entity];
    const search = (document.querySelector("[data-table-search]") || {}).value || "";
    const filter = (document.querySelector("[data-table-filter]") || {}).value || "";
    const params = new URLSearchParams();
    if (search.trim()) params.set("q", search.trim());
    if (filter) params.set(config.filters[0].key, filter);
    const suffix = params.toString() ? "?" + params.toString() : "";
    const response = await apiRequest(config.endpoint + suffix);
    records[entity] = response.data;
    renderTable(entity, records[entity]);
  }

  async function deleteEntity(entity, id) {
    const item = (records[entity] || []).find(function (record) { return String(record.id) === String(id); });
    if (!item) return;
    const label = item.name || item.title;
    if (!window.confirm('Delete "' + label + '"? This action cannot be undone.')) return;
    try {
      const response = await apiRequest(entities[entity].endpoint + "/" + encodeURIComponent(id), { method: "DELETE" });
      await fetchEntity(entity);
      await updatePageStats();
      showToast(response.message || entities[entity].label + " deleted.");
    } catch (error) {
      handlePageError(error);
    }
  }

  function initManagementTable(entity) {
    const config = entities[entity];
    const form = document.getElementById("entity-form");
    const addButton = document.querySelector("[data-add-entity]");
    if (addButton) addButton.addEventListener("click", function () {
      if (entity === "tasks" && employees.length === 0) {
        showToast("Add an employee before creating an assigned task.", "warning");
        return;
      }
      openEntityModal(entity);
    });
    document.querySelectorAll("[data-table-search]").forEach(function (input) {
      input.addEventListener("input", function () {
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(function () {
          fetchEntity(entity).catch(handlePageError);
        }, 250);
      });
    });
    document.querySelectorAll("[data-table-filter]").forEach(function (input) {
      input.addEventListener("change", function () { fetchEntity(entity).catch(handlePageError); });
    });
    if (form) form.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!form.reportValidity()) return;
      const recordId = document.getElementById("entity-record-id").value;
      const formData = new FormData(form);
      const body = {};
      config.fields.forEach(function (field) {
        const value = formData.get(field.key);
        body[field.key] = field.type === "number" ? Number(value) : String(value || "").trim();
      });
      if (entity === "tasks") body.employee_id = Number(body.employee_id);
      const submit = form.querySelector('[type="submit"]');
      submit.disabled = true;
      try {
        const path = config.endpoint + (recordId ? "/" + encodeURIComponent(recordId) : "");
        const response = await apiRequest(path, { method: recordId ? "PUT" : "POST", body: body });
        await fetchEntity(entity);
        await updatePageStats();
        bootstrap.Modal.getInstance(document.getElementById("entity-modal")).hide();
        form.reset();
        showToast(response.message || config.label + (recordId ? " updated." : " created."));
      } catch (error) {
        handlePageError(error);
      } finally {
        submit.disabled = false;
      }
    });

    const params = new URLSearchParams(window.location.search);
    const search = document.querySelector("[data-table-search]");
    if (search && params.has("search")) search.value = params.get("search");
  }

  function setMetric(name, value) {
    document.querySelectorAll('[data-metric="' + name + '"]').forEach(function (element) {
      element.textContent = String(value == null ? 0 : value).padStart(2, "0");
    });
  }

  async function updatePageStats() {
    const response = await apiRequest("/api/dashboard");
    const stats = response.data.stats;
    setMetric("users", stats.total_users);
    setMetric("employees", stats.total_employees);
    setMetric("services", stats.total_services);
    setMetric("tasks", stats.pending_tasks);
    setMetric("completed", stats.completed_tasks);
    setMetric("active-users", stats.active_users);
    setMetric("active-employees", stats.active_employees);
    setMetric("departments", stats.departments);
    setMetric("in-progress", stats.in_progress_tasks);
    setMetric("high-priority", stats.high_priority_tasks);
    setMetric("service-categories", stats.service_categories);
    const activeUserCount = document.getElementById("active-user-count");
    if (activeUserCount) activeUserCount.textContent = String(stats.active_users == null ? 0 : stats.active_users).padStart(2, "0");
    const activeEmployeeCount = document.getElementById("active-employee-count");
    if (activeEmployeeCount) activeEmployeeCount.textContent = String(stats.active_employees == null ? 0 : stats.active_employees).padStart(2, "0");
    const departmentCount = document.getElementById("department-count");
    if (departmentCount) departmentCount.textContent = String(stats.departments == null ? 0 : stats.departments).padStart(2, "0");
    const totalServices = document.getElementById("service-total");
    if (totalServices) totalServices.textContent = String(stats.total_services == null ? 0 : stats.total_services).padStart(2, "0");
    const serviceCategories = document.getElementById("service-categories");
    if (serviceCategories) serviceCategories.textContent = String(stats.service_categories == null ? 0 : stats.service_categories).padStart(2, "0");
    const inProgress = document.getElementById("in-progress-count");
    if (inProgress) inProgress.textContent = String(stats.in_progress_tasks == null ? 0 : stats.in_progress_tasks).padStart(2, "0");
    const completed = document.getElementById("completed-count");
    if (completed) completed.textContent = String(stats.completed_tasks == null ? 0 : stats.completed_tasks).padStart(2, "0");
    const highPriority = document.getElementById("high-priority-count");
    if (highPriority) highPriority.textContent = String(stats.high_priority_tasks == null ? 0 : stats.high_priority_tasks).padStart(2, "0");
    return response.data;
  }

  function renderActivities(items) {
    const activityList = document.querySelector("[data-activity-list]");
    if (!activityList) return;
    activityList.innerHTML = items.length ? items.slice(0, 5).map(function (activity) {
      return '<div class="activity-item"><span class="activity-icon"><i class="bi ' + escapeHtml(activity.icon) +
        '"></i></span><div class="activity-text"><strong>' + escapeHtml(activity.record_name) + "</strong> " +
        escapeHtml(activity.action) + '<span class="activity-time">' + formatDate(activity.created_at) + "</span></div></div>";
    }).join("") : '<div class="empty-state">No recent activity to display.</div>';
  }

  function setChart(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    if (charts[canvasId]) charts[canvasId].destroy();
    charts[canvasId] = new Chart(canvas, config);
    return charts[canvasId];
  }

  function reportChartOptions() {
    return {
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "top",
          align: "end",
          labels: { usePointStyle: true, boxWidth: 6, color: "#7d879e", font: { family: "DM Sans", size: 10 } }
        },
        tooltip: { backgroundColor: "#142044", padding: 10, titleFont: { size: 10 }, bodyFont: { size: 10 } }
      },
      scales: {
        x: { grid: { display: false }, border: { display: false }, ticks: { color: "#9aa3b4", font: { size: 9 } } },
        y: { beginAtZero: true, grid: { color: "#f0f2f6" }, border: { display: false }, ticks: { precision: 0, color: "#9aa3b4", font: { size: 9 }, padding: 8 } }
      }
    };
  }

  function renderReports(reportData) {
    const colors = ["#4169e1", "#28ae80", "#eda63f", "#9570dd", "#56b9cf", "#ed7787"];
    const monthRows = reportData.monthly.users;
    const taskRows = reportData.monthly.completed_tasks;
    const monthlyMap = function (rows) {
      const result = {};
      rows.forEach(function (row) { result[row.period] = Number(row.value); });
      return result;
    };
    const usersByMonth = monthlyMap(monthRows);
    const tasksByMonth = monthlyMap(taskRows);
    const periods = Array.from({ length: 7 }, function (_, index) {
      const date = new Date();
      date.setDate(1);
      date.setMonth(date.getMonth() - 6 + index);
      return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0");
    });
    const monthlyLabels = periods.map(function (period) {
      return new Date(period + "-01T00:00:00").toLocaleDateString(undefined, { month: "short" });
    });
    const datasets = [
      { label: "New users", data: periods.map(function (period) { return usersByMonth[period] || 0; }), borderColor: colors[0], backgroundColor: "rgba(65,105,225,.08)", fill: true, tension: .4, pointRadius: 3, borderWidth: 2 },
      { label: "Completed tasks", data: periods.map(function (period) { return tasksByMonth[period] || 0; }), borderColor: colors[1], backgroundColor: "transparent", fill: false, tension: .4, pointRadius: 3, borderWidth: 2 }
    ];
    const lineChart = setChart("overview-chart", {
      type: "line",
      data: {
        labels: monthlyLabels,
        datasets: datasets
      },
      options: Object.assign({ interaction: { intersect: false, mode: "index" } }, reportChartOptions())
    });
    const periodSelect = document.querySelector("[data-chart-period]");
    if (periodSelect && lineChart) periodSelect.addEventListener("change", function () {
      if (periodSelect.value === "Last 30 days") {
        const usersByDay = monthlyMap(reportData.daily.users);
        const tasksByDay = monthlyMap(reportData.daily.completed_tasks);
        const today = new Date();
        const dayPeriods = Array.from({ length: 30 }, function (_, index) {
          const date = new Date(today);
          date.setDate(today.getDate() - 29 + index);
          return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0") + "-" +
            String(date.getDate()).padStart(2, "0");
        });
        lineChart.data.labels = dayPeriods.map(function (period) {
          return new Date(period + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
        });
        lineChart.data.datasets[0].data = dayPeriods.map(function (period) { return usersByDay[period] || 0; });
        lineChart.data.datasets[1].data = dayPeriods.map(function (period) { return tasksByDay[period] || 0; });
        lineChart.options.scales.x.ticks.maxTicksLimit = 6;
      } else {
        lineChart.data.labels = monthlyLabels;
        lineChart.data.datasets[0].data = datasets[0].data;
        lineChart.data.datasets[1].data = datasets[1].data;
        lineChart.options.scales.x.ticks.maxTicksLimit = 7;
      }
      lineChart.update();
    });

    const serviceCategories = reportData.services.by_category;
    const serviceChartId = document.getElementById("service-performance-chart") ? "service-performance-chart" : "service-chart";
    setChart(serviceChartId, {
      type: document.getElementById("service-performance-chart") ? "bar" : "doughnut",
      data: {
        labels: serviceCategories.map(function (item) { return item.label; }),
        datasets: [{
          label: "Services",
          data: serviceCategories.map(function (item) { return Number(item.value); }),
          backgroundColor: serviceCategories.map(function (_, index) { return colors[index % colors.length]; }),
          borderRadius: 6,
          borderWidth: 0,
          maxBarThickness: 36,
          hoverOffset: 5
        }]
      },
      options: document.getElementById("service-performance-chart")
        ? Object.assign({ indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, grid: { color: "#f0f2f6" }, border: { display: false }, ticks: { precision: 0, color: "#8e98ab", font: { size: 9 } } }, y: { grid: { display: false }, border: { display: false }, ticks: { color: "#8e98ab", font: { size: 9 } } } } }, { maintainAspectRatio: false })
        : { maintainAspectRatio: false, cutout: "72%", plugins: { legend: { position: "bottom", labels: { usePointStyle: true, boxWidth: 7, padding: 14, color: "#7d879e", font: { family: "DM Sans", size: 9 } } } } }
    });
    const departments = reportData.employees.by_department;
    setChart("department-chart", {
      type: "bar",
      data: {
        labels: departments.map(function (item) { return item.label; }),
        datasets: [{ label: "Employees", data: departments.map(function (item) { return Number(item.value); }), backgroundColor: "#6684eb", borderRadius: 6, maxBarThickness: 36 }]
      },
      options: Object.assign({}, reportChartOptions(), { plugins: { legend: { display: false } } })
    });
    const activeUsers = document.getElementById("report-active-users");
    const inactiveUsers = document.getElementById("report-inactive-users");
    if (activeUsers) activeUsers.textContent = String(reportData.totals.active_users || 0);
    if (inactiveUsers) inactiveUsers.textContent = String(reportData.totals.inactive_users || 0);
  }

  async function initDashboardOrReports() {
    const [dashboardResponse, reportsResponse] = await Promise.all([
      apiRequest("/api/dashboard"),
      apiRequest("/api/reports")
    ]);
    setMetric("users", dashboardResponse.data.stats.total_users);
    setMetric("employees", dashboardResponse.data.stats.total_employees);
    setMetric("services", dashboardResponse.data.stats.total_services);
    setMetric("tasks", dashboardResponse.data.stats.pending_tasks);
    setMetric("completed", dashboardResponse.data.stats.completed_tasks);
    renderActivities(dashboardResponse.data.activities);
    renderReports(reportsResponse.data);
  }

  async function initSettings() {
    const response = await apiRequest("/api/settings");
    currentSettings = response.data;
    setProfile(currentAdmin, currentSettings);
    const profile = currentSettings.profile;
    const preferences = currentSettings.preferences;
    document.getElementById("profile-name").value = profile.name || "";
    document.getElementById("profile-email").value = profile.email || "";
    document.getElementById("profile-timezone").value = preferences.timezone || "America/New_York";
    ["email_notifications", "task_notifications", "activity_notifications", "compact_mode"].forEach(function (key) {
      const input = document.getElementById(key);
      if (input) {
        input.checked = Boolean(preferences[key]);
        input.dataset.preference = key;
      }
    });
    document.body.classList.toggle("compact-mode", Boolean(preferences.compact_mode));

    const profileForm = document.getElementById("profile-form");
    profileForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!profileForm.reportValidity()) return;
      const submit = profileForm.querySelector('[type="submit"]');
      submit.disabled = true;
      try {
        const result = await apiRequest("/api/settings", {
          method: "PUT",
          body: {
            name: document.getElementById("profile-name").value.trim(),
            email: document.getElementById("profile-email").value.trim(),
            timezone: document.getElementById("profile-timezone").value
          }
        });
        currentSettings = result.data;
        currentAdmin = result.data.profile;
        setProfile(currentAdmin, currentSettings);
        showToast(result.message || "Profile settings saved.");
      } catch (error) {
        handlePageError(error);
      } finally {
        submit.disabled = false;
      }
    });
    document.querySelectorAll("[data-preference]").forEach(function (input) {
      input.addEventListener("change", async function () {
        const key = input.dataset.preference;
        input.disabled = true;
        try {
          const result = await apiRequest("/api/settings", { method: "PUT", body: { [key]: input.checked } });
          currentSettings = result.data;
          if (key === "compact_mode") document.body.classList.toggle("compact-mode", input.checked);
          showToast(result.message || "Preference updated.");
        } catch (error) {
          input.checked = !input.checked;
          handlePageError(error);
        } finally {
          input.disabled = false;
        }
      });
    });
  }

  async function init() {
    if (page === "login") {
      try {
        await initializeSession();
      } catch (error) {
        showLoginError(error.message);
      }
      initLogin();
      return;
    }

    initShell();
    try {
      await initializeSession();
      if (page === "settings") {
        await initSettings();
      } else if (entities[page]) {
        if (page === "tasks") {
          const employeeResponse = await apiRequest("/api/employees");
          employees = employeeResponse.data;
        }
        initManagementTable(page);
        const query = new URLSearchParams(window.location.search);
        const search = document.querySelector("[data-table-search]");
        if (search && query.has("search")) search.value = query.get("search");
        await Promise.all([fetchEntity(page), updatePageStats()]);
      }
      if (page === "dashboard" || page === "reports") await initDashboardOrReports();
    } catch (error) {
      handlePageError(error);
    }

    const printReport = document.getElementById("print-report");
    if (printReport) printReport.addEventListener("click", function () { window.print(); });
  }

  init();
})();
