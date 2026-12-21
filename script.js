let latestInventory = [];
let predictionRequest = 0;
let inventoryRequest = 0;

document.getElementById("predictionForm").addEventListener("submit", function(event) {
    event.preventDefault();
    sendData();
});

async function sendData() {
    const requestId = ++predictionRequest;
    document.getElementById("predictionResult").textContent = '';
    const form = document.getElementById("predictionForm");
    const formData = new FormData(form);

    // Convert formData to JSON object
    const jsonObject = {};
    formData.forEach((value, key) => {
        jsonObject[key] = value;
    });

    // Parse numerical values
    jsonObject.Store = parseInt(jsonObject.Store);
    jsonObject.Dept = parseInt(jsonObject.Dept);
    jsonObject.Temperature = parseFloat(jsonObject.Temperature);
    jsonObject.MarkDown1 = parseFloat(jsonObject.MarkDown1);
    jsonObject.MarkDown2 = parseFloat(jsonObject.MarkDown2);
    jsonObject.MarkDown4 = parseFloat(jsonObject.MarkDown4);
    jsonObject.MarkDown5 = parseFloat(jsonObject.MarkDown5);
    jsonObject.Size = parseInt(jsonObject.Size);
    jsonObject.Type_A = document.getElementById('Type_A').checked ? 1 : 0;
    jsonObject.Type_B = document.getElementById('Type_B').checked ? 1 : 0;
    jsonObject.Type_C = document.getElementById('Type_C').checked ? 1 : 0;
    jsonObject.Month = parseInt(jsonObject.Month);
    jsonObject.Day = parseInt(jsonObject.Day);
    jsonObject.isHoliday = jsonObject.isHoliday === "true" ? 1 : 0;

    delete jsonObject.type;

    try {
        const response = await fetch('/predict', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(jsonObject)
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Prediction unavailable');
        if (requestId !== predictionRequest) return;
        document.getElementById("predictionResult").textContent = `${data.prediction} $`;
    } catch (error) {
        if (requestId !== predictionRequest) return;
        document.getElementById("predictionResult").textContent = 'Prediction unavailable. Check the inputs and local server.';
    }
}

async function lookupSales() {
    const requestId = ++inventoryRequest;
    latestInventory = [];
    const output = document.getElementById("previousSale");
    output.textContent = "Looking up sales…";
    const store = document.getElementById("storeSelect").value;
    const dept = document.getElementById("deptSelect").value;
    try {
        const response = await fetch(`/get_data?store_number=${store}&dept_number=${dept}`);
        if (!response.ok) throw new Error("Lookup failed");
        const rows = await response.json();
        if (requestId !== inventoryRequest) return;
        if (!Array.isArray(rows)) throw new Error("Invalid response");
        if (!rows.length) {
            output.textContent = "No previous sale available";
            return;
        }
        // Each target week repeats the same earlier sale. No observation date is recorded.
        const amount = rows[0].Last_Known_Inventory;
        if (!Number.isFinite(amount) || rows.some(row =>
            row.Store !== store || row.Dept !== dept || row.Last_Known_Inventory !== amount
        )) throw new Error("Inconsistent sales data");
        const price = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"});
        output.textContent = `Store ${store}, department ${dept}: ${price.format(amount)}`;
        latestInventory = [{store, dept, inventory: amount}];
    } catch (error) {
        if (requestId !== inventoryRequest) return;
        output.textContent = "Sales unavailable. Check the local server and try again.";
    }
}

for (const id of ["storeSelect", "deptSelect"]) {
    document.getElementById(id).addEventListener("change", () => {
        ++inventoryRequest;
        latestInventory = [];
        document.getElementById("previousSale").textContent = "Look up sales for this selection.";
    });
}

document.getElementById("inventory_form").addEventListener("submit", function(event) {
    event.preventDefault();
    lookupSales();
});

document.getElementById("email-form").addEventListener("submit", function(event) {
    event.preventDefault();

    // Get email address
    const email = document.getElementById("email").value;

    // Get prediction data
    const predictionData = document.getElementById("predictionResult").textContent;

    // Preserve the original API field name for existing clients.
    const data = {email, predictionData, inventoryData: latestInventory};

    // Send data to Flask API
    fetch('/send-email', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
    })
    .then(async response => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Email delivery failed");
        return data;
    })
    .then(data => {
        alert(data.message); // Show success message
    })
    .catch(error => {
        console.error('Error:', error);
        alert('Failed to send email. Please try again later.');
    });
});

async function populateDropdowns() {
    populateStoreDropdown();
    populateDeptDropdown();
}

function populateStoreDropdown() {
    const storeSelect = document.getElementById("storeSelect");
    for (let i = 1; i <= 45; i++) {
        const option = document.createElement("option");
        option.text = `Store ${i}`;
        option.value = i;
        storeSelect.add(option);
    }
}

function populateDeptDropdown() {
    const deptSelect = document.getElementById("deptSelect");
    for (let i = 1; i <= 99; i++) {
        const option = document.createElement("option");
        option.text = `Dept ${i}`;
        option.value = i;
        deptSelect.add(option);
    }
}

// Initialize the page
populateDropdowns();
