
let csrfToken = "";

// Get CSRF Token
async function getCSRFToken() {
    const response = await fetch("/api/customer/csrf", {
        credentials: "same-origin"
    });

    const result = await response.json();

    if (!response.ok || !result.success) {
        throw new Error("Unable to start secure session.");
    }

    csrfToken = result.data.csrf_token;
}

// Display message
function showMessage(message, type = "danger") {
    const box = document.getElementById("message");

    if (box) {
        box.textContent = message;
        box.className = `alert alert-${type}`;
    }
}

// Customer Login
const loginForm = document.getElementById("loginForm");

if (loginForm) {

    getCSRFToken().catch(error => showMessage(error.message));

    loginForm.addEventListener("submit", async function(event) {
        event.preventDefault();

        const button = document.getElementById("loginBtn");

        button.disabled = true;
        button.textContent = "Logging in...";

        try {
            if (!csrfToken) {
                await getCSRFToken();
            }

            const response = await fetch("/api/customer/login", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken
                },
                body: JSON.stringify({
                    email: document.getElementById("email").value.trim(),
                    password: document.getElementById("password").value
                })
            });

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(result.error || "Login failed.");
            }

            window.location.href = "/user-dashboard.html";

        } catch (error) {
            showMessage(error.message);
            button.disabled = false;
            button.textContent = "Login";
        }
    });
}


// Customer Registration
const registerForm = document.getElementById("registerForm");

if (registerForm) {

    getCSRFToken().catch(error => showMessage(error.message));

    registerForm.addEventListener("submit", async function(event) {
        event.preventDefault();

        const button = document.getElementById("registerBtn");

        const name = document.getElementById("name").value.trim();
        const email = document.getElementById("email").value.trim();
        const password = document.getElementById("password").value;
        const confirmPassword =
            document.getElementById("confirmPassword").value;

        if (password.length < 8) {
            showMessage("Password must contain at least 8 characters.");
            return;
        }

        if (password !== confirmPassword) {
            showMessage("Passwords do not match.");
            return;
        }

        button.disabled = true;
        button.textContent = "Creating Account...";

        try {
            if (!csrfToken) {
                await getCSRFToken();
            }

            const response = await fetch("/api/customer/register", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken
                },
                body: JSON.stringify({
                    name: name,
                    email: email,
                    password: password
                })
            });

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(result.error || "Registration failed.");
            }

            showMessage(
                "Account created successfully! Please login.",
                "success"
            );

            registerForm.reset();

            setTimeout(() => {
                window.location.href = "/user-login.html";
            }, 1200);

        } catch (error) {
            showMessage(error.message);
        } finally {
            button.disabled = false;
            button.textContent = "Create Account";
        }
    });
}
