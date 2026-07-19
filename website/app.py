from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os
from werkzeug.utils import secure_filename
import json
import random 

app = Flask(__name__)
app.secret_key = 'your_secret_key'


DB_NAME = '/tmp/foodapp.db' if os.environ.get('VERCEL') else 'foodapp.db'

def get_upload_path():
    return '/tmp/uploads' if os.environ.get('VERCEL') else os.path.join('website', 'static', 'uploads')

def init_db():
    upload_dir = get_upload_path()
    os.makedirs(upload_dir, exist_ok=True)
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    def table_not_exists(table_name):
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
        return cursor.fetchone() is None

    if table_not_exists('users'):
        cursor.execute('''
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user'
            );
        ''')

    if table_not_exists('menu'):
        cursor.execute('''
            CREATE TABLE menu (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                price REAL NOT NULL,
                category TEXT,
                image_path TEXT
            );
        ''')

    if table_not_exists('orders'):
        cursor.execute('''
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                menu_name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                note TEXT,
                order_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                seller TEXT,
                status TEXT DEFAULT 'pending'
            );
        ''')

    if table_not_exists('shop_info'):
        cursor.execute('''
            CREATE TABLE shop_info (
                seller_id TEXT PRIMARY KEY,
                shop_address TEXT,
                phone TEXT,
                qr_payment TEXT,
                qr_line TEXT,
                FOREIGN KEY (seller_id) REFERENCES users(username)
            );
        ''')

    user_exists = cursor.execute("SELECT * FROM users WHERE username = 'admin'").fetchone()
    if not user_exists:
        hashed = generate_password_hash("admin123")
        cursor.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                       ("admin", hashed, "seller"))

    conn.commit()
    conn.close()

def add_rejected_column_if_not_exists():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'rejected_by' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN rejected_by TEXT")
        conn.commit()
    conn.close()

def add_nameuser_column_if_not_exists():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'nameuser' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN nameuser TEXT")
        conn.commit()
    conn.close()

def add_bill_image_column_if_not_exists():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'bill_image' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN bill_image TEXT")
        conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


init_db() 
add_rejected_column_if_not_exists()  
add_nameuser_column_if_not_exists()
add_bill_image_column_if_not_exists()

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        selected_role = data.get('role')

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            if user['role'] != selected_role:
                return jsonify({'status': 'error', 'message': 'เลือกบทบาทไม่ตรงกับบัญชีนี้'})

            session['user'] = user['username']
            session['role'] = user['role']

            if user['role'] == 'seller':
                return jsonify({'status': 'success', 'redirect': url_for('seller_dashboard')})
            elif user['role'] == 'rider':
                return jsonify({'status': 'success', 'redirect': url_for('rider_dashboard')})
            else:
                return jsonify({'status': 'success', 'redirect': url_for('dashboard')})
        else:
            return jsonify({'status': 'error', 'message': 'ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง'})

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm = request.form['confirm']
        role = request.form['role']

        if password != confirm:
            flash("Passwords do not match", "danger")
            return redirect(url_for('register'))

        conn = get_db_connection()
        existing_user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()

        if existing_user:
            flash("Username already exists", "danger")
            conn.close()
            return redirect(url_for('register'))

        hashed = generate_password_hash(password)
        conn.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)', (username, hashed, role))
        conn.commit()
        conn.close()

        flash("Registration successful. Please login.", "success")
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/forgot', methods=['GET', 'POST'])
def forgot():
    if request.method == 'POST':
        username = request.form['username']
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if user:
            flash("Reset link (mock): Your password is admin123", "info")
        else:
            flash("User not found", "danger")

    return render_template('forgot.html')

@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect(url_for('login'))

    menu_items = []
    if session.get('role') == 'user':
        conn = get_db_connection()
        menu_items = conn.execute('SELECT * FROM menu').fetchall()
        conn.close()
        menu_items = list(menu_items)  
        random.shuffle(menu_items)   

    CATEGORY_LABELS = {
        "dishCustom": "ตามสั่ง",
        "dishSomtum": "ส้มตำ",
        "dishSteak": "สเต็ก",
        "dishDessert": "ของหวาน",
        "dishNoodle": "ก๋วยเตี๋ยว",
        "dishSnack": "ของทานเล่น"
    }

    return render_template(
        'dashboard.html',
        user=session['user'],
        role=session.get('role'),
        menu_items=menu_items,
        CATEGORY_LABELS=CATEGORY_LABELS
    )

@app.route('/my_orders')
def my_orders():
    user = session.get('user') 
    if not user:
        return jsonify({'status': 'error', 'message': 'unauthorized'}), 401

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE nameuser=?", (user,))
    rows = cursor.fetchall()
    conn.close()

    orders = []
    for row in rows:
        orders.append({
            'id': row[0],
            'menu_name': row[1],
            'quantity': row[4],
            'price': row[3],
            'note': row[5],
            'status': row[8],
            'seller': row[7],
            'order_time': row[6],
        })

    return jsonify({'status': 'success', 'orders': orders})

@app.route('/order_detail')
def order_detail():
    user = session.get('user')  
    if not user:
        return redirect(url_for('login'))

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE nameuser=?", (user,))
    rows = cursor.fetchall()
    conn.close()

    orders = []
    for row in rows:
        orders.append({
            'menu_name': row[1],
            'quantity': row[4],
            'price': row[3],
            'note': row[5],
            'status': row[8],
            'seller': row[7],
            'location': row[9] if len(row) > 9 else ""
        })

    return render_template('order_detail.html', orders=orders)

@app.route('/place_order', methods=['POST'])
def place_order():
    user = session.get('user')
    if not user:
        return jsonify({'status': 'error', 'message': 'User not logged in'}), 401

    data = request.json
    menu_name = data.get('name')
    category = data.get('category')
    price = data.get('price')
    quantity = data.get('quantity')
    note = data.get('note')
    seller = data.get('seller') or "unknown"
    location = data.get('location') or ""

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'location' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN location TEXT")
    if 'nameuser' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN nameuser TEXT")

    cursor.execute(
        '''
        INSERT INTO orders (menu_name, category, price, quantity, note, seller, status, location, nameuser)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (menu_name, category, price, quantity, note, seller, 'pending', location, user)
    )
    
    order_id = cursor.lastrowid  
    conn.commit()
    conn.close()

    return jsonify({'status': 'success', 'order_id': order_id}) 

@app.route('/payment')
def payment():
    order_id = request.args.get('order_id')
    paid = request.args.get('paid')

    if not order_id:
        return "Missing order_id", 400

    conn = get_db_connection()
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()

    if not order:
        return "Order not found", 404

    shop_info = conn.execute("SELECT qr_payment, qr_line FROM shop_info WHERE seller_id = ?", (order['seller'],)).fetchone()
    conn.close()

    return render_template('payment.html', order=order, shop_info=shop_info, paid=paid)

@app.route('/upload_bill', methods=['POST'])
def upload_bill():
    order_id = request.form.get('order_id')
    bill = request.files.get('bill_image')

    if not bill:
        return "No bill uploaded", 400

    filename = secure_filename(f"bill_{order_id}.png")
    upload_dir = get_upload_path()
    os.makedirs(upload_dir, exist_ok=True)  
    path = os.path.join(upload_dir, filename)
    bill.save(path)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'bill_image' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN bill_image TEXT")
   
    cursor.execute("UPDATE orders SET bill_image = ? WHERE id = ?", (filename, order_id))
    conn.commit()
    conn.close()

    return redirect(url_for('payment', order_id=order_id, paid=1))

@app.route('/category/<category_name>')
def category_filter(category_name):
    if 'user' not in session:
        return redirect(url_for('login'))
    
    menu_items = []
    if session.get('role') == 'user':
        conn = get_db_connection()
        menu_items = conn.execute('SELECT * FROM menu WHERE category = ?', (category_name,)).fetchall()
        conn.close()

    CATEGORY_LABELS = {
        'dishCustom': 'ตามสั่ง',
        'dishSomtum': 'ส้มตำ',
        'dishSteak': 'สเต็ก',
        'dishDessert': 'ของหวาน',
        'dishNoodle': 'ก๋วยเตี๋ยว',
        'dishSnack': 'ของทานเล่น'
    }

    return render_template(
        'category_view.html',
        user=session['user'],
        role=session.get('role'),
        category=category_name,
        menu_items=menu_items,
        CATEGORY_LABELS=CATEGORY_LABELS
    )

@app.route('/seller/dashboard')
def seller_dashboard():
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    seller_username = session['user']
    conn = get_db_connection()

    rows = conn.execute(
        'SELECT * FROM orders WHERE seller = ?',
        (seller_username,)
    ).fetchall()

    shop_info = conn.execute(
        'SELECT shop_address, phone, qr_payment, qr_line FROM shop_info WHERE seller_id = ?',
        (seller_username,)
    ).fetchone()

    conn.close()

    order_dicts = [dict(row) for row in rows]
    status_priority = {
        'pending': 1,
        'confirmed': 2,
        'delivering': 3,
        'delivered': 4,
        'rejected': 5  
    }

    order_dicts.sort(key=lambda o: status_priority.get(o['status'], 99))

    return render_template(
        'seller_dashboard.html',
        seller=seller_username,
        orders=order_dicts,
        seller_shop_address=shop_info['shop_address'] if shop_info else '',
        seller_phone=shop_info['phone'] if shop_info else '',
        seller_qr_payment=shop_info['qr_payment'] if shop_info else '',
        seller_qr_line=shop_info['qr_line'] if shop_info else ''
    )

@app.route('/seller_decline_order/<int:order_id>', methods=['POST'])
def seller_decline_order(order_id):
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = "rejected" WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    return '', 204

@app.route('/update_shop_info', methods=['POST'])
def update_shop_info():
    seller_id = session.get('user')
    address = request.form.get('shop_address')
    phone = request.form.get('shop_phone')

    qr_payment = request.files.get('qr_payment')
    qr_line = request.files.get('qr_line')

    qr_payment_filename = None
    qr_line_filename = None
    upload_dir = get_upload_path()

    if qr_payment and qr_payment.filename != '':
        filename = secure_filename(f"{seller_id}_qr_payment.png")
        path = os.path.join(upload_dir, filename)
        qr_payment.save(path)
        qr_payment_filename = filename

    if qr_line and qr_line.filename != '':
        filename = secure_filename(f"{seller_id}_qr_line.png")
        path = os.path.join(upload_dir, filename)
        qr_line.save(path)
        qr_line_filename = filename

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO shop_info (seller_id, shop_address, phone, qr_payment, qr_line)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(seller_id) DO UPDATE SET
            shop_address = excluded.shop_address,
            phone = excluded.phone,
            qr_payment = COALESCE(excluded.qr_payment, shop_info.qr_payment),
            qr_line = COALESCE(excluded.qr_line, shop_info.qr_line)
    """, (seller_id, address, phone, qr_payment_filename, qr_line_filename))

    conn.commit()
    conn.close()

    flash("อัปเดตรายละเอียดร้านค้าเรียบร้อยแล้ว", "success")
    return redirect(url_for('seller_dashboard'))

@app.route('/seller/orders')
def seller_orders():
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    conn = get_db_connection()
    orders = conn.execute('SELECT * FROM orders WHERE seller = ? ORDER BY order_time DESC', (session['user'],)).fetchall()
    conn.close()

    return render_template('seller_orders.html', orders=orders)

@app.route('/seller/new-orders')
def new_orders():
    if 'user' not in session or session.get('role') != 'seller':
        return jsonify({'orders': []})

    conn = get_db_connection()
    orders = conn.execute(
        'SELECT * FROM orders WHERE seller = ? AND (status IS NULL OR status = "pending") ORDER BY order_time ASC',
        (session['user'],)
    ).fetchall()
    conn.close()

    return jsonify({'orders': [dict(o) for o in orders]})

@app.route('/seller/accept-order/<int:order_id>', methods=['POST'])
def accept_order(order_id):
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = "accepted" WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'success'})

@app.route('/confirm_order/<int:order_id>', methods=['POST'])
def confirm_order(order_id):
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = \"confirmed\" WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    return '', 204

@app.route('/seller/manage-menu')
def manage_menu():
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    conn = get_db_connection()
    menu_items = conn.execute('SELECT * FROM menu WHERE seller = ?', (session['user'],)).fetchall()
    conn.close()

    return render_template('manage_menu.html', seller=session['user'], menu_items=menu_items)

@app.route('/seller/add-menu', methods=['POST'])
def add_menu():
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    name = request.form['name']
    description = request.form['description']
    price = request.form['price']
    category = request.form['category']
    seller = session['user']

    image_file = request.files['image']
    if image_file.filename != '':
        filename = secure_filename(image_file.filename)
        upload_path = os.path.join(get_upload_path(), filename)
        image_file.save(upload_path)
        image_path = filename  
    else:
        image_path = None

    conn = get_db_connection()
    conn.execute('''
        INSERT INTO menu (seller, name, description, price, category, image_path)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (seller, name, description, price, category, image_path))
    conn.commit()
    conn.close()

    flash("Menu item added successfully!", "success")
    return redirect(url_for('manage_menu'))

@app.route('/seller/delete-menu/<int:menu_id>', methods=['POST'])
def delete_menu(menu_id):
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    conn = get_db_connection()
    menu = conn.execute('SELECT image_path FROM menu WHERE id = ? AND seller = ?', (menu_id, session['user'])).fetchone()
    
    if menu:
        image_path = menu['image_path']
        full_path = os.path.join(get_upload_path(), image_path)
        if os.path.exists(full_path):
            os.remove(full_path)
        conn.execute('DELETE FROM menu WHERE id = ?', (menu_id,))
        conn.commit()
    conn.close()

    flash('Menu item deleted.', 'info')
    return redirect(url_for('manage_menu'))

@app.route('/seller/edit-menu/<int:menu_id>', methods=['GET', 'POST'])
def edit_menu(menu_id):
    if 'user' not in session or session.get('role') != 'seller':
        return redirect(url_for('login'))

    conn = get_db_connection()

    if request.method == 'POST':
        name = request.form['name'].strip()
        description = request.form['description'].strip()
        price = request.form['price']
        category = request.form['category']
        image_file = request.files['image']

        if not name or not price:
            flash("Please fill in all required fields", "danger")
            return redirect(url_for('manage_menu'))

        existing = conn.execute('SELECT image_path FROM menu WHERE id = ? AND seller = ?', (menu_id, session['user'])).fetchone()
        if not existing:
            conn.close()
            flash("Menu item not found.", "danger")
            return redirect(url_for('manage_menu'))

        current_image_path = existing['image_path']

        if image_file and image_file.filename != '':
            filename = secure_filename(image_file.filename)
            image_path = filename
            image_file.save(os.path.join(get_upload_path(), filename))
        else:
            image_path = current_image_path  

        conn.execute('''
            UPDATE menu
            SET name = ?, description = ?, price = ?, category = ?, image_path = ?
            WHERE id = ? AND seller = ?
        ''', (name, description, price, category, image_path, menu_id, session['user']))

        conn.commit()
        conn.close()
        flash("Menu item updated successfully!", "success")
        return redirect(url_for('manage_menu'))

    else:
        menu = conn.execute('SELECT * FROM menu WHERE id = ? AND seller = ?', (menu_id, session['user'])).fetchone()
        conn.close()

        if menu:
            return render_template('edit_menu.html', menu=menu)
        else:
            flash("Menu not found.", "danger")
            return redirect(url_for('manage_menu'))

@app.route('/submit_order', methods=['POST'])
def submit_order():
    data = request.json
    menu_name = data.get('name')
    category = data.get('category')
    price = data.get('price')
    quantity = data.get('quantity')
    note = data.get('note')
    seller = data.get('seller') or "unknown"
    location = data.get('location') or ""

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(orders)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'location' not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN location TEXT")

    cursor.execute(
        '''
        INSERT INTO orders (menu_name, category, price, quantity, note, seller, status, location)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (menu_name, category, price, quantity, note, seller, 'pending', location)
    )
    conn.commit()
    conn.close()

    return jsonify({'status': 'success'})

@app.route('/seller/update-status/<int:order_id>', methods=['POST'])
def update_status(order_id):
    new_status = request.json.get('status')
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = ? WHERE id = ?', (new_status, order_id))
    conn.commit()
    conn.close()
    return jsonify({'status': 'success'})

@app.route('/seller/order/<int:order_id>')
def view_order(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    conn.close()

    if not order:
        return "Order not found", 404

    return render_template('seller_order_detail.html', order=order, status=order['status'])

@app.route('/rider/dashboard')
def rider_dashboard():
    if 'user' not in session or session.get('role') != 'rider':
        return redirect(url_for('login'))

    rider_username = session['user']
    conn = get_db_connection()
    orders = conn.execute(
        '''
        SELECT * FROM orders
        WHERE status IN ('confirmed', 'delivering', 'delivered')
        AND (rejected_by IS NULL OR rejected_by NOT LIKE ?)
        ORDER BY order_time DESC
        ''',
        (f'%{rider_username}%',)
    ).fetchall()

    delivered_orders = [o for o in orders if o['status'] == 'delivered']
    delivered_count = len(delivered_orders)
    total_income = sum(o['price'] * 0.10 for o in delivered_orders)

    conn.close()

    return render_template(
        'rider_dashboard.html',
        rider=rider_username,
        orders=orders,
        delivered_count=delivered_count,
        total_income=total_income
    )

@app.route('/rider_accept_order/<int:order_id>', methods=['POST'])
def rider_accept_order(order_id):
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = ? WHERE id = ?', ('delivering', order_id))
    conn.commit()
    conn.close()
    return redirect(url_for('rider_dashboard'))

@app.route('/rider/new-orders')
def rider_new_orders():
    if 'user' not in session or session.get('role') != 'rider':
        return jsonify({'orders': []})

    conn = get_db_connection()
    orders = conn.execute(
        'SELECT * FROM orders WHERE status = "confirmed" ORDER BY order_time ASC'
    ).fetchall()
    conn.close()

    return jsonify({'orders': [dict(o) for o in orders]})

@app.route('/rider_decline_order/<int:order_id>', methods=['POST'])
def rider_decline_order(order_id):
    db = get_db_connection()
    db.execute('UPDATE orders SET status = "declined" WHERE id = ?', (order_id,))
    db.commit()
    db.close()
    return redirect(url_for('rider_dashboard'))

@app.route('/reject_order/<int:order_id>', methods=['POST'])
def reject_order(order_id):
    rider = session.get('user')
    if not rider:
        return redirect(url_for('login'))

    conn = get_db_connection()
    order = conn.execute('SELECT rejected_by FROM orders WHERE id = ?', (order_id,)).fetchone()
    rejected_by = order['rejected_by'] or ''

    if rider not in rejected_by:
        updated_rejected_by = rejected_by + f',{rider}' if rejected_by else rider
        conn.execute('UPDATE orders SET rejected_by = ? WHERE id = ?', (updated_rejected_by, order_id))
        conn.commit()

    conn.close()
    return redirect(url_for('rider_dashboard'))

@app.route('/rider/complete/<int:order_id>', methods=['POST'])
def rider_complete_order(order_id):
    rider = session.get('user')
    if not rider:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('UPDATE orders SET status = ? WHERE id = ? AND status = ?', ('delivered', order_id, 'delivering'))
    conn.commit()
    conn.close()
    
    return redirect(url_for('rider_dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return render_template('logout.html')

if __name__ == '__main__':
    app.run(debug=True)