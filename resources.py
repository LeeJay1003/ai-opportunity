import csv
import io
import os
import secrets
import sqlite3
from datetime import date, datetime
from math import ceil
from urllib.parse import quote, urlparse

from flask import Response, abort, flash, g, redirect, render_template, request, send_from_directory, url_for
from werkzeug.utils import safe_join

from upload_security import MAX_UPLOAD_BYTES, validate_upload


CASE_STATUSES = ["草稿", "待审核", "已发布", "已归档"]
PARTNER_REVIEW_STATUSES = ["草稿", "待审核", "已发布", "已归档"]
PARTNER_TYPES = ["AI厂商", "集成商", "高校院所", "行业专家", "软件服务商", "硬件设备商", "其他"]
COOPERATION_STATUSES = ["待对接", "已对接", "合作中", "暂停合作"]
PARTNER_LEVELS = ["核心", "重点", "普通", "储备"]
PROJECT_STATUSES = ["线索", "洽谈中", "实施中", "已完成", "已暂停"]
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
DOCUMENT_EXTENSIONS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "zip"}
PRODUCT_MATERIAL_TYPES = ["产品宣传册", "产品介绍PPT", "产品介绍视频", "产品图片", "其他宣传附件", "外部学习链接"]
PRODUCT_PRICE_UNITS = ["元/套", "元/年", "元/月", "元/账号", "元/次", "元/项目", "其他"]
PRODUCT_BILLING_MODELS = ["一次性", "订阅制", "按量计费", "组合报价"]
CUSTOM_FIELD_TYPES = ["单行文字", "多行文字", "数字", "金额", "日期", "单选", "多选", "网址"]
MAX_PRODUCT_UPLOAD_TOTAL_BYTES = 200 * 1024 * 1024


def init_resource_db(db):
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS excellent_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            organization_id INTEGER NOT NULL,
            customer_name TEXT,
            industry TEXT,
            ai_scene TEXT,
            region TEXT,
            key_technologies TEXT,
            introduction TEXT NOT NULL,
            pain_points TEXT,
            solution TEXT,
            outcomes TEXT,
            amount REAL NOT NULL DEFAULT 0,
            completed_date TEXT,
            support_units TEXT,
            support_contact TEXT,
            support_phone TEXT,
            tags TEXT,
            status TEXT NOT NULL DEFAULT '待审核',
            cover_image TEXT,
            cover_original_name TEXT,
            attachment TEXT,
            attachment_original_name TEXT,
            source_opportunity_id INTEGER,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(source_opportunity_id) REFERENCES opportunities(id),
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS ecosystem_partners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            short_name TEXT,
            partner_type TEXT,
            location TEXT,
            address TEXT,
            contact_name TEXT,
            contact_phone TEXT,
            wechat TEXT,
            email TEXT,
            website TEXT,
            capability_intro TEXT NOT NULL,
            products TEXT,
            ai_scenes TEXT,
            industries TEXT,
            service_regions TEXT,
            cooperation_status TEXT NOT NULL DEFAULT '待对接',
            partner_level TEXT NOT NULL DEFAULT '储备',
            review_status TEXT NOT NULL DEFAULT '待审核',
            remarks TEXT,
            attachment TEXT,
            attachment_original_name TEXT,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS case_partners (
            case_id INTEGER NOT NULL,
            partner_id INTEGER NOT NULL,
            PRIMARY KEY(case_id, partner_id),
            FOREIGN KEY(case_id) REFERENCES excellent_cases(id) ON DELETE CASCADE,
            FOREIGN KEY(partner_id) REFERENCES ecosystem_partners(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS partner_projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            partner_id INTEGER NOT NULL,
            project_name TEXT NOT NULL,
            customer_name TEXT,
            amount REAL NOT NULL DEFAULT 0,
            project_date TEXT,
            status TEXT NOT NULL DEFAULT '线索',
            summary TEXT,
            case_id INTEGER,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(partner_id) REFERENCES ecosystem_partners(id) ON DELETE CASCADE,
            FOREIGN KEY(case_id) REFERENCES excellent_cases(id) ON DELETE SET NULL,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS standard_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            tagline TEXT,
            description TEXT NOT NULL,
            tags TEXT,
            core_features TEXT,
            advantages TEXT,
            industries TEXT,
            customer_types TEXT,
            scenarios TEXT,
            pain_points TEXT,
            provider_unit TEXT,
            support_unit TEXT,
            product_owner TEXT,
            owner_phone TEXT,
            support_contact TEXT,
            support_phone TEXT,
            service_hours TEXT,
            presales_process TEXT,
            cover_image TEXT,
            cover_original_name TEXT,
            organization_id INTEGER NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS product_price_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            version_name TEXT NOT NULL,
            standard_price REAL NOT NULL DEFAULT 0,
            price_unit TEXT,
            billing_model TEXT,
            add_ons TEXT,
            minimum_order TEXT,
            discount_notes TEXT,
            price_updated_at TEXT,
            sort_order INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(product_id) REFERENCES standard_products(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS product_materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            material_type TEXT NOT NULL,
            file_path TEXT,
            original_name TEXT,
            external_url TEXT,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(product_id) REFERENCES standard_products(id) ON DELETE CASCADE,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS product_custom_fields (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            field_type TEXT NOT NULL,
            field_value TEXT,
            is_required INTEGER NOT NULL DEFAULT 0,
            field_options TEXT,
            help_text TEXT,
            sort_order INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(product_id) REFERENCES standard_products(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_cases_status_org ON excellent_cases(status, organization_id);
        CREATE INDEX IF NOT EXISTS idx_cases_creator_status ON excellent_cases(created_by, status);
        CREATE INDEX IF NOT EXISTS idx_cases_region ON excellent_cases(region);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_cases_source_unique ON excellent_cases(source_opportunity_id) WHERE source_opportunity_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS idx_partners_review ON ecosystem_partners(review_status);
        CREATE INDEX IF NOT EXISTS idx_partners_creator_review ON ecosystem_partners(created_by, review_status);
        CREATE INDEX IF NOT EXISTS idx_projects_partner ON partner_projects(partner_id);
        CREATE INDEX IF NOT EXISTS idx_products_org_updated ON standard_products(organization_id, updated_at);
        CREATE INDEX IF NOT EXISTS idx_product_versions_product ON product_price_versions(product_id, sort_order);
        CREATE INDEX IF NOT EXISTS idx_product_materials_product ON product_materials(product_id, id);
        CREATE INDEX IF NOT EXISTS idx_product_fields_product ON product_custom_fields(product_id, sort_order);
        """
    )


def register_resource_routes(app, get_db, login_required, city_required, audit):
    app.jinja_env.globals.update(
        case_statuses=CASE_STATUSES,
        partner_review_statuses=PARTNER_REVIEW_STATUSES,
        partner_types=PARTNER_TYPES,
        cooperation_statuses=COOPERATION_STATUSES,
        partner_levels=PARTNER_LEVELS,
        project_statuses=PROJECT_STATUSES,
        product_material_types=PRODUCT_MATERIAL_TYPES,
        product_price_units=PRODUCT_PRICE_UNITS,
        product_billing_models=PRODUCT_BILLING_MODELS,
        custom_field_types=CUSTOM_FIELD_TYPES,
    )

    def safe_float(value):
        try:
            return max(float(value or 0), 0)
        except ValueError:
            return 0

    def selected_ids(name):
        result = []
        for value in request.form.getlist(name):
            try:
                result.append(int(value))
            except (TypeError, ValueError):
                continue
        return result

    def valid_url(value):
        if not value:
            return True
        parsed = urlparse(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    def save_upload(file, folder, allowed):
        if not file or not file.filename:
            return None, None
        original = os.path.basename(file.filename.replace("\x00", "")).strip()[:255]
        extension = original.rsplit(".", 1)[-1].lower() if "." in original else ""
        if extension not in allowed:
            raise ValueError("文件格式不支持")
        content = file.stream.read(MAX_UPLOAD_BYTES + 1)
        validate_upload(content, extension)
        file.stream.seek(0)
        relative = f"{folder}/{datetime.now():%Y%m}/{secrets.token_hex(16)}.{extension}"
        target = os.path.join(app.config["UPLOAD_FOLDER"], relative)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        file.save(target)
        return relative, original

    def case_row(case_id):
        row = get_db().execute(
            """SELECT c.*, o.name organization_name, u.display_name creator
               FROM excellent_cases c JOIN organizations o ON o.id=c.organization_id
               JOIN users u ON u.id=c.created_by WHERE c.id=?""",
            (case_id,),
        ).fetchone()
        if not row:
            abort(404)
        if g.user["role"] != "city" and row["status"] != "已发布" and row["created_by"] != g.user["id"]:
            abort(403)
        return row

    def editable_case(case):
        return g.user["role"] == "city" or (case["created_by"] == g.user["id"] and case["status"] in {"草稿", "待审核"})

    def partner_row(partner_id):
        row = get_db().execute(
            """SELECT p.*, u.display_name creator FROM ecosystem_partners p
               JOIN users u ON u.id=p.created_by WHERE p.id=?""",
            (partner_id,),
        ).fetchone()
        if not row:
            abort(404)
        if g.user["role"] != "city" and row["review_status"] != "已发布" and row["created_by"] != g.user["id"]:
            abort(403)
        return row

    def editable_partner(partner):
        return g.user["role"] == "city" or (partner["created_by"] == g.user["id"] and partner["review_status"] in {"草稿", "待审核"})

    def can_manage_products():
        return g.user["role"] == "city" or g.user["grid_id"] is None

    def product_row(product_id):
        row = get_db().execute(
            """SELECT p.*,o.name organization_name,u.display_name creator
               FROM standard_products p JOIN organizations o ON o.id=p.organization_id
               JOIN users u ON u.id=p.created_by WHERE p.id=?""",
            (product_id,),
        ).fetchone()
        if not row:
            abort(404)
        return row

    def editable_product(product):
        return g.user["role"] == "city" or (
            g.user["grid_id"] is None and product["organization_id"] == g.user["organization_id"]
        )

    def indexed_form_rows(prefix, fields):
        rows = []
        for raw_index in request.form.getlist(f"{prefix}_index"):
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                continue
            row = {field: request.form.get(f"{prefix}_{field}_{index}", "").strip() for field in fields}
            row["index"] = index
            rows.append(row)
        return rows

    def product_form_context(data, product=None, versions=None, materials=None, material_rows=None, custom_fields=None):
        return render_template(
            "product_form.html",
            product=product,
            data=data,
            versions=versions or [],
            materials=materials or [],
            material_rows=material_rows or [],
            custom_fields=custom_fields or [],
        )

    def case_form_context(data, case=None, selected_partner_ids=None):
        db = get_db()
        orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
        if g.user["role"] == "city":
            partners = db.execute("SELECT id,name,review_status FROM ecosystem_partners ORDER BY name").fetchall()
        else:
            partners = db.execute(
                "SELECT id,name,review_status FROM ecosystem_partners WHERE review_status='已发布' OR created_by=? ORDER BY name",
                (g.user["id"],),
            ).fetchall()
        return render_template(
            "case_form.html", case=case, data=data, orgs=orgs, partners=partners,
            selected_partner_ids=selected_partner_ids or [],
        )

    def partner_form_context(data, partner=None):
        return render_template("partner_form.html", partner=partner, data=data)

    @app.after_request
    def upload_response_security(response):
        if request.path.startswith("/uploads/"):
            response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'none'"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Cache-Control"] = "private, no-store, max-age=0"
        return response

    @app.route("/uploads/<path:filename>")
    @login_required
    def protected_upload(filename):
        normalized = os.path.normpath(filename)
        if normalized.startswith("..") or os.path.isabs(normalized):
            abort(404)
        db = get_db()
        case = db.execute(
            "SELECT status,created_by FROM excellent_cases WHERE cover_image=? OR attachment=?",
            (normalized, normalized),
        ).fetchone()
        partner = db.execute(
            "SELECT review_status,created_by FROM ecosystem_partners WHERE attachment=?",
            (normalized,),
        ).fetchone()
        product = db.execute(
            """SELECT p.id FROM standard_products p
               WHERE p.cover_image=? OR EXISTS(
                   SELECT 1 FROM product_materials m WHERE m.product_id=p.id AND m.file_path=?
               )""",
            (normalized, normalized),
        ).fetchone()
        if not case and not partner and not product:
            abort(404)
        if g.user["role"] != "city" and not product:
            allowed = (case and (case["status"] == "已发布" or case["created_by"] == g.user["id"])) or (partner and (partner["review_status"] == "已发布" or partner["created_by"] == g.user["id"]))
            if not allowed:
                abort(403 if case or partner else 404)
        # Recheck legacy files too, before serving any bytes (including Range requests).
        target = safe_join(app.config["UPLOAD_FOLDER"], normalized)
        if not target or not os.path.isfile(target):
            abort(404)
        extension = normalized.rsplit(".", 1)[-1].lower()
        try:
            with open(target, "rb") as uploaded:
                validate_upload(uploaded.read(MAX_UPLOAD_BYTES + 1), extension)
        except ValueError:
            abort(415, description="附件未通过安全检查，已禁止访问。请重新上传普通文档。")
        except OSError:
            abort(404)
        is_image = extension in IMAGE_EXTENSIONS
        return send_from_directory(
            app.config["UPLOAD_FOLDER"], normalized,
            as_attachment=not is_image or request.args.get("download") == "1",
            mimetype=None if is_image else "application/octet-stream",
            conditional=False, etag=False,
        )

    def product_payload():
        data = {
            field: request.form.get(field, "").strip()
            for field in (
                "name", "tagline", "description", "tags", "core_features", "advantages",
                "industries", "customer_types", "scenarios", "pain_points", "provider_unit",
                "support_unit", "product_owner", "owner_phone", "support_contact", "support_phone",
                "service_hours", "presales_process",
            )
        }
        versions = indexed_form_rows("version", (
            "name", "price", "unit", "billing", "add_ons", "minimum_order",
            "discount_notes", "price_updated_at", "sort_order",
        ))
        materials = indexed_form_rows("material", ("title", "type", "url"))
        custom_fields = indexed_form_rows("custom", (
            "name", "type", "value", "required", "options", "help", "sort_order",
        ))
        errors = []
        total_upload_bytes = 0
        for file in request.files.values():
            if not file.filename:
                continue
            position = file.stream.tell()
            file.stream.seek(0, os.SEEK_END)
            size = file.stream.tell()
            file.stream.seek(position)
            if size > MAX_UPLOAD_BYTES:
                errors.append(f"附件“{file.filename}”超过50MB，请压缩后重新上传")
            total_upload_bytes += size
        if total_upload_bytes > MAX_PRODUCT_UPLOAD_TOTAL_BYTES:
            errors.append("单次提交的全部文件合计不能超过200MB，请减少附件或分次添加")
        if not data["name"] or not data["description"]:
            errors.append("请填写产品名称和产品详细介绍")
        for row in versions:
            if not row["name"] and any(row[field] for field in row if field not in {"index", "name"}):
                errors.append("价格版本填写了内容时，版本名称不能为空")
            if row["unit"] and row["unit"] not in PRODUCT_PRICE_UNITS:
                errors.append("价格单位选项无效")
            if row["billing"] and row["billing"] not in PRODUCT_BILLING_MODELS:
                errors.append("计费模式选项无效")
        for row in materials:
            if row["url"] and not valid_url(row["url"]):
                errors.append("宣传资料链接需要以 http:// 或 https:// 开头")
            if row["type"] and row["type"] not in PRODUCT_MATERIAL_TYPES:
                errors.append("宣传资料类型无效")
        for row in custom_fields:
            if not row["name"] and any(row[field] for field in row if field not in {"index", "name", "sort_order"}):
                errors.append("自定义字段填写了内容时，字段名称不能为空")
            if row["type"] and row["type"] not in CUSTOM_FIELD_TYPES:
                errors.append("自定义字段类型无效")
            if row["required"] == "1" and not row["value"]:
                errors.append(f"自定义字段“{row['name'] or '未命名'}”为必填项")
            if row["type"] == "网址" and row["value"] and not valid_url(row["value"]):
                errors.append(f"自定义字段“{row['name']}”需要填写有效网址")
        return data, versions, materials, custom_fields, errors

    def save_product_children(db, product_id, versions, custom_fields):
        db.execute("DELETE FROM product_price_versions WHERE product_id=?", (product_id,))
        for position, row in enumerate(versions):
            if not row["name"]:
                continue
            db.execute(
                """INSERT INTO product_price_versions(product_id,version_name,standard_price,price_unit,billing_model,add_ons,minimum_order,discount_notes,price_updated_at,sort_order)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (product_id, row["name"], safe_float(row["price"]), row["unit"], row["billing"], row["add_ons"],
                 row["minimum_order"], row["discount_notes"], row["price_updated_at"] or None,
                 int(row["sort_order"]) if row["sort_order"].isdigit() else position),
            )
        db.execute("DELETE FROM product_custom_fields WHERE product_id=?", (product_id,))
        for position, row in enumerate(custom_fields):
            if not row["name"]:
                continue
            db.execute(
                """INSERT INTO product_custom_fields(product_id,field_name,field_type,field_value,is_required,field_options,help_text,sort_order)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (product_id, row["name"], row["type"] or "单行文字", row["value"], 1 if row["required"] == "1" else 0,
                 row["options"], row["help"], int(row["sort_order"]) if row["sort_order"].isdigit() else position),
            )

    def save_product_materials(db, product_id, rows):
        for row in rows:
            file = request.files.get(f"material_file_{row['index']}")
            if not row["url"] and (not file or not file.filename):
                continue
            if row["type"] == "产品介绍视频" and file and file.filename:
                raise ValueError("产品介绍视频请填写外部学习链接，暂不直接上传视频文件")
            path = original_name = None
            if file and file.filename:
                path, original_name = save_upload(file, "product-materials", DOCUMENT_EXTENSIONS | IMAGE_EXTENSIONS)
            title = row["title"] or original_name or "产品宣传资料"
            material_type = row["type"] or ("外部学习链接" if row["url"] else "其他宣传附件")
            db.execute(
                """INSERT INTO product_materials(product_id,title,material_type,file_path,original_name,external_url,created_by)
                   VALUES (?,?,?,?,?,?,?)""",
                (product_id, title, material_type, path, original_name, row["url"], g.user["id"]),
            )

    @app.route("/products")
    @login_required
    def products():
        db = get_db()
        q = request.args.get("q", "").strip()
        params = []
        where = ""
        if q:
            where = " WHERE p.name LIKE ? OR p.tagline LIKE ? OR p.description LIKE ? OR p.tags LIKE ? OR p.core_features LIKE ? OR p.scenarios LIKE ?"
            params = [f"%{q}%"] * 6
        rows = db.execute(
            f"""SELECT p.*,o.name organization_name,u.display_name creator,
                COUNT(DISTINCT v.id) version_count,COUNT(DISTINCT m.id) material_count,
                MIN(CASE WHEN v.standard_price>0 THEN v.standard_price END) starting_price
                FROM standard_products p JOIN organizations o ON o.id=p.organization_id
                JOIN users u ON u.id=p.created_by
                LEFT JOIN product_price_versions v ON v.product_id=p.id
                LEFT JOIN product_materials m ON m.product_id=p.id
                {where} GROUP BY p.id ORDER BY p.updated_at DESC,p.id DESC""",
            params,
        ).fetchall()
        stats = db.execute(
            """SELECT COUNT(DISTINCT p.id) total,COUNT(DISTINCT v.id) versions,COUNT(DISTINCT m.id) materials
               FROM standard_products p LEFT JOIN product_price_versions v ON v.product_id=p.id
               LEFT JOIN product_materials m ON m.product_id=p.id"""
        ).fetchone()
        return render_template("products.html", products=rows, stats=stats, can_create=can_manage_products())

    @app.route("/products/new", methods=["GET", "POST"])
    @login_required
    def product_new():
        if not can_manage_products():
            abort(403)
        if request.method == "POST":
            data, versions, material_rows, custom_fields, errors = product_payload()
            try:
                cover, cover_name = save_upload(request.files.get("cover_image"), "product-covers", IMAGE_EXTENSIONS)
            except ValueError as error:
                errors.append(str(error)); cover = cover_name = None
            if errors:
                for error in dict.fromkeys(errors):
                    flash(error, "error")
                return product_form_context(data, versions=versions, material_rows=material_rows, custom_fields=custom_fields)
            db = get_db()
            fields = (
                "name", "tagline", "description", "tags", "core_features", "advantages", "industries",
                "customer_types", "scenarios", "pain_points", "provider_unit", "support_unit", "product_owner",
                "owner_phone", "support_contact", "support_phone", "service_hours", "presales_process",
            )
            cur = db.execute(
                f"INSERT INTO standard_products({','.join(fields)},cover_image,cover_original_name,organization_id,created_by) VALUES ({','.join('?' for _ in range(len(fields)+4))})",
                tuple(data[field] for field in fields) + (cover, cover_name, g.user["organization_id"], g.user["id"]),
            )
            try:
                save_product_children(db, cur.lastrowid, versions, custom_fields)
                save_product_materials(db, cur.lastrowid, material_rows)
            except ValueError as error:
                db.rollback(); flash(str(error), "error")
                return product_form_context(data, versions=versions, material_rows=material_rows, custom_fields=custom_fields)
            audit("create", "standard_product", cur.lastrowid, data["name"])
            db.commit()
            flash("AI标准产品已创建", "success")
            return redirect(url_for("product_detail", product_id=cur.lastrowid))
        return product_form_context({})

    @app.route("/products/<int:product_id>")
    @login_required
    def product_detail(product_id):
        product = product_row(product_id); db = get_db()
        versions = db.execute("SELECT * FROM product_price_versions WHERE product_id=? ORDER BY sort_order,id", (product_id,)).fetchall()
        materials = db.execute("SELECT * FROM product_materials WHERE product_id=? ORDER BY id", (product_id,)).fetchall()
        custom_fields = db.execute("SELECT * FROM product_custom_fields WHERE product_id=? ORDER BY sort_order,id", (product_id,)).fetchall()
        return render_template(
            "product_detail.html", product=product, versions=versions, materials=materials,
            custom_fields=custom_fields, can_edit=editable_product(product),
        )

    @app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
    @login_required
    def product_edit(product_id):
        product = product_row(product_id)
        if not editable_product(product):
            abort(403)
        db = get_db()
        existing_materials = db.execute("SELECT * FROM product_materials WHERE product_id=? ORDER BY id", (product_id,)).fetchall()
        if request.method == "POST":
            data, versions, material_rows, custom_fields, errors = product_payload()
            try:
                cover, cover_name = save_upload(request.files.get("cover_image"), "product-covers", IMAGE_EXTENSIONS)
            except ValueError as error:
                errors.append(str(error)); cover = cover_name = None
            if errors:
                for error in dict.fromkeys(errors):
                    flash(error, "error")
                return product_form_context(data, product, versions, existing_materials, material_rows, custom_fields)
            fields = (
                "name", "tagline", "description", "tags", "core_features", "advantages", "industries",
                "customer_types", "scenarios", "pain_points", "provider_unit", "support_unit", "product_owner",
                "owner_phone", "support_contact", "support_phone", "service_hours", "presales_process",
            )
            assignments = ",".join(f"{field}=?" for field in fields)
            db.execute(
                f"UPDATE standard_products SET {assignments},cover_image=?,cover_original_name=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                tuple(data[field] for field in fields) + (cover or product["cover_image"], cover_name or product["cover_original_name"], product_id),
            )
            delete_ids = selected_ids("delete_material_ids")
            if delete_ids:
                placeholders = ",".join("?" for _ in delete_ids)
                db.execute(f"DELETE FROM product_materials WHERE product_id=? AND id IN ({placeholders})", (product_id, *delete_ids))
            try:
                save_product_children(db, product_id, versions, custom_fields)
                save_product_materials(db, product_id, material_rows)
            except ValueError as error:
                db.rollback(); flash(str(error), "error")
                return product_form_context(data, product, versions, existing_materials, material_rows, custom_fields)
            audit("edit", "standard_product", product_id, data["name"])
            db.commit()
            flash("产品内容已更新", "success")
            return redirect(url_for("product_detail", product_id=product_id))
        versions = [
            {
                "index": index, "name": row["version_name"], "price": row["standard_price"],
                "unit": row["price_unit"], "billing": row["billing_model"], "add_ons": row["add_ons"],
                "minimum_order": row["minimum_order"], "discount_notes": row["discount_notes"],
                "price_updated_at": row["price_updated_at"], "sort_order": row["sort_order"],
            }
            for index, row in enumerate(db.execute("SELECT * FROM product_price_versions WHERE product_id=? ORDER BY sort_order,id", (product_id,)))
        ]
        custom_fields = [
            {
                "index": index, "name": row["field_name"], "type": row["field_type"],
                "value": row["field_value"], "required": str(row["is_required"]),
                "options": row["field_options"], "help": row["help_text"], "sort_order": row["sort_order"],
            }
            for index, row in enumerate(db.execute("SELECT * FROM product_custom_fields WHERE product_id=? ORDER BY sort_order,id", (product_id,)))
        ]
        return product_form_context(dict(product), product, versions, existing_materials, [], custom_fields)

    @app.post("/products/<int:product_id>/delete")
    @city_required
    def product_delete(product_id):
        product = product_row(product_id); db = get_db()
        db.execute("DELETE FROM standard_products WHERE id=?", (product_id,))
        audit("delete", "standard_product", product_id, product["name"])
        db.commit()
        flash("产品已删除，已上传文件暂予保留以便恢复", "warning")
        return redirect(url_for("products"))

    @app.route("/cases")
    @login_required
    def cases():
        db = get_db()
        filters, params = [], []
        if g.user["role"] != "city":
            filters.append("(c.status='已发布' OR c.created_by=?)")
            params.append(g.user["id"])
        q = request.args.get("q", "").strip()
        if q:
            filters.append("(c.title LIKE ? OR c.customer_name LIKE ? OR c.introduction LIKE ? OR c.tags LIKE ? OR c.key_technologies LIKE ? OR c.region LIKE ?)")
            params.extend([f"%{q}%"] * 6)
        for field in ("industry", "ai_scene", "region", "status"):
            value = request.args.get(field, "").strip()
            if value:
                filters.append(f"c.{field}=?")
                params.append(value)
        org = request.args.get("org", "").strip()
        if org:
            filters.append("o.code=?")
            params.append(org)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        total_rows = db.execute(
            f"""SELECT COUNT(DISTINCT c.id)
                FROM excellent_cases c JOIN organizations o ON o.id=c.organization_id
                {where}""",
            params,
        ).fetchone()[0]
        per_page = 12
        total_pages = max(ceil(total_rows / per_page), 1)
        page = min(max(request.args.get("page", 1, type=int), 1), total_pages)
        rows = db.execute(
            f"""SELECT c.*,o.name organization_name,
                GROUP_CONCAT(DISTINCT p.name) partner_names
                FROM excellent_cases c JOIN organizations o ON o.id=c.organization_id
                LEFT JOIN case_partners cp ON cp.case_id=c.id
                LEFT JOIN ecosystem_partners p ON p.id=cp.partner_id
                {where} GROUP BY c.id ORDER BY (c.status='已发布') DESC,c.updated_at DESC,c.id DESC
                LIMIT ? OFFSET ?""",
            [*params, per_page, (page - 1) * per_page],
        ).fetchall()
        orgs = db.execute("SELECT * FROM organizations WHERE code!='city' ORDER BY id").fetchall()
        industries = db.execute("SELECT DISTINCT industry FROM excellent_cases WHERE industry!='' ORDER BY industry").fetchall()
        scenes = db.execute("SELECT DISTINCT ai_scene FROM excellent_cases WHERE ai_scene!='' ORDER BY ai_scene").fetchall()
        regions = db.execute("SELECT DISTINCT region FROM excellent_cases WHERE region IS NOT NULL AND region!='' ORDER BY region").fetchall()
        stats = db.execute("SELECT COUNT(*) total,SUM(status='已发布') published,COALESCE(SUM(amount),0) amount FROM excellent_cases").fetchone()
        pagination_args = {key: request.args.get(key) for key in ("q", "industry", "ai_scene", "region", "org", "status") if request.args.get(key)}
        return render_template(
            "cases.html", cases=rows, orgs=orgs, industries=industries, scenes=scenes,
            regions=regions, stats=stats, total_rows=total_rows, page=page,
            total_pages=total_pages, page_start=max(1, page - 2),
            page_end=min(total_pages, page + 2), pagination_args=pagination_args,
        )

    @app.route("/cases/new", methods=["GET", "POST"])
    @login_required
    def case_new():
        db = get_db()
        source = None
        source_id = request.args.get("opportunity_id", type=int) or request.form.get("source_opportunity_id", type=int)
        if source_id:
            source = db.execute("SELECT * FROM opportunities WHERE id=? AND deleted_at IS NULL", (source_id,)).fetchone()
            if not source or source["status"] != "已签约":
                abort(400, "只有已签约商机可以转为案例")
            if g.user["role"] != "city" and source["organization_id"] != g.user["organization_id"]:
                abort(403)
            if g.user["grid_id"] is not None and source["grid_id"] != g.user["grid_id"]:
                abort(403)
            existing = db.execute("SELECT id FROM excellent_cases WHERE source_opportunity_id=?", (source_id,)).fetchone()
            if existing:
                return redirect(url_for("case_detail", case_id=existing["id"]))
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            introduction = request.form.get("introduction", "").strip()
            if not title or not introduction:
                flash("请填写案例名称和案例介绍", "error")
                return case_form_context(dict(request.form), selected_partner_ids=selected_ids("partner_ids"))
            try:
                cover, cover_name = save_upload(request.files.get("cover_image"), "case-covers", IMAGE_EXTENSIONS)
                attachment, attachment_name = save_upload(request.files.get("attachment"), "case-files", DOCUMENT_EXTENSIONS)
            except ValueError as error:
                flash(str(error), "error")
                return case_form_context(dict(request.form), selected_partner_ids=selected_ids("partner_ids"))
            org_id = request.form.get("organization_id", type=int) if g.user["role"] == "city" else g.user["organization_id"]
            org_id = org_id or g.user["organization_id"]
            status = request.form.get("status", "待审核") if g.user["role"] == "city" else request.form.get("status", "待审核")
            if g.user["role"] != "city" and status not in {"草稿", "待审核"}:
                status = "待审核"
            code = f"CASE-{datetime.now():%Y%m%d}-{secrets.randbelow(9000)+1000}"
            cur = db.execute(
                """INSERT INTO excellent_cases(code,title,organization_id,customer_name,industry,ai_scene,region,key_technologies,introduction,pain_points,solution,outcomes,amount,completed_date,support_units,support_contact,support_phone,tags,status,cover_image,cover_original_name,attachment,attachment_original_name,source_opportunity_id,created_by)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code, title, org_id, request.form.get("customer_name", "").strip(), request.form.get("industry", "").strip(), request.form.get("ai_scene", "").strip(), request.form.get("region", "").strip(), request.form.get("key_technologies", "").strip(), introduction, request.form.get("pain_points", "").strip(), request.form.get("solution", "").strip(), request.form.get("outcomes", "").strip(), safe_float(request.form.get("amount")), request.form.get("completed_date") or None, request.form.get("support_units", "").strip(), request.form.get("support_contact", "").strip(), request.form.get("support_phone", "").strip(), request.form.get("tags", "").strip(), status, cover, cover_name, attachment, attachment_name, source_id, g.user["id"]),
            )
            for partner_id in selected_ids("partner_ids"):
                db.execute("INSERT OR IGNORE INTO case_partners(case_id,partner_id) VALUES (?,?)", (cur.lastrowid, partner_id))
            audit("create", "excellent_case", cur.lastrowid, code)
            db.commit()
            flash("优秀案例已创建", "success")
            return redirect(url_for("case_detail", case_id=cur.lastrowid))
        data = {}
        if source:
            data = {
                "title": source["title"], "organization_id": source["organization_id"], "customer_name": source["customer_name"],
                "industry": source["industry"], "introduction": source["summary"] or source["ai_need"], "pain_points": source["ai_need"],
                "solution": source["product_solution"], "amount": source["amount"], "support_units": source["support_units"],
                "support_contact": source["support_contacts"], "status": "待审核", "source_opportunity_id": source["id"],
            }
        return case_form_context(data)

    @app.route("/cases/<int:case_id>")
    @login_required
    def case_detail(case_id):
        case = case_row(case_id)
        db = get_db()
        partners = db.execute("SELECT p.* FROM ecosystem_partners p JOIN case_partners cp ON cp.partner_id=p.id WHERE cp.case_id=? ORDER BY p.name", (case_id,)).fetchall()
        source = db.execute("SELECT id,code,title,organization_id,grid_id FROM opportunities WHERE id=? AND deleted_at IS NULL", (case["source_opportunity_id"],)).fetchone() if case["source_opportunity_id"] else None
        if source and g.user["role"] != "city" and source["organization_id"] != g.user["organization_id"]:
            source = None
        if source and g.user["grid_id"] is not None and source["grid_id"] != g.user["grid_id"]:
            source = None
        return render_template("case_detail.html", case=case, partners=partners, source=source, can_edit=editable_case(case))

    @app.route("/cases/<int:case_id>/edit", methods=["GET", "POST"])
    @login_required
    def case_edit(case_id):
        case = case_row(case_id)
        if not editable_case(case):
            abort(403)
        db = get_db()
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            introduction = request.form.get("introduction", "").strip()
            if not title or not introduction:
                flash("请填写案例名称和案例介绍", "error")
                return case_form_context(dict(request.form), case, selected_ids("partner_ids"))
            try:
                cover, cover_name = save_upload(request.files.get("cover_image"), "case-covers", IMAGE_EXTENSIONS)
                attachment, attachment_name = save_upload(request.files.get("attachment"), "case-files", DOCUMENT_EXTENSIONS)
            except ValueError as error:
                flash(str(error), "error")
                return case_form_context(dict(request.form), case, selected_ids("partner_ids"))
            org_id = request.form.get("organization_id", type=int) if g.user["role"] == "city" else case["organization_id"]
            status = request.form.get("status", case["status"])
            if g.user["role"] != "city" and status not in {"草稿", "待审核"}:
                status = "待审核"
            db.execute(
                """UPDATE excellent_cases SET title=?,organization_id=?,customer_name=?,industry=?,ai_scene=?,region=?,key_technologies=?,introduction=?,pain_points=?,solution=?,outcomes=?,amount=?,completed_date=?,support_units=?,support_contact=?,support_phone=?,tags=?,status=?,cover_image=?,cover_original_name=?,attachment=?,attachment_original_name=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (title, org_id, request.form.get("customer_name", "").strip(), request.form.get("industry", "").strip(), request.form.get("ai_scene", "").strip(), request.form.get("region", "").strip(), request.form.get("key_technologies", "").strip(), introduction, request.form.get("pain_points", "").strip(), request.form.get("solution", "").strip(), request.form.get("outcomes", "").strip(), safe_float(request.form.get("amount")), request.form.get("completed_date") or None, request.form.get("support_units", "").strip(), request.form.get("support_contact", "").strip(), request.form.get("support_phone", "").strip(), request.form.get("tags", "").strip(), status, cover or case["cover_image"], cover_name or case["cover_original_name"], attachment or case["attachment"], attachment_name or case["attachment_original_name"], case_id),
            )
            db.execute("DELETE FROM case_partners WHERE case_id=?", (case_id,))
            for partner_id in selected_ids("partner_ids"):
                db.execute("INSERT OR IGNORE INTO case_partners(case_id,partner_id) VALUES (?,?)", (case_id, partner_id))
            audit("edit", "excellent_case", case_id, case["code"])
            db.commit()
            flash("案例内容已更新", "success")
            return redirect(url_for("case_detail", case_id=case_id))
        selected = [row[0] for row in db.execute("SELECT partner_id FROM case_partners WHERE case_id=?", (case_id,))]
        return case_form_context(dict(case), case, selected)

    @app.post("/cases/<int:case_id>/status")
    @city_required
    def case_status(case_id):
        case = case_row(case_id)
        status = request.form.get("status")
        if status not in CASE_STATUSES:
            abort(400)
        db = get_db()
        db.execute("UPDATE excellent_cases SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, case_id))
        audit("change_status", "excellent_case", case_id, status)
        db.commit()
        flash(f"案例状态已更新为“{status}”", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.post("/cases/<int:case_id>/delete")
    @city_required
    def case_delete(case_id):
        case = case_row(case_id)
        db = get_db()
        db.execute("DELETE FROM excellent_cases WHERE id=?", (case_id,))
        audit("delete", "excellent_case", case_id, case["code"])
        db.commit()
        flash("案例已删除，已上传文件暂予保留以便恢复", "warning")
        return redirect(url_for("cases"))

    @app.route("/cases/export")
    @city_required
    def cases_export():
        rows = get_db().execute(
            """SELECT c.*,o.name organization_name,GROUP_CONCAT(DISTINCT p.name) partner_names
               FROM excellent_cases c JOIN organizations o ON o.id=c.organization_id
               LEFT JOIN case_partners cp ON cp.case_id=c.id LEFT JOIN ecosystem_partners p ON p.id=cp.partner_id
               GROUP BY c.id ORDER BY c.updated_at DESC"""
        ).fetchall()
        output = io.StringIO(); output.write("\ufeff")
        writer = csv.writer(output)
        writer.writerow(["案例编号", "案例名称", "所属单位", "客户", "行业", "AI场景", "案例区域", "关键技术", "案例介绍", "痛点", "解决方案", "成效", "金额（元）", "完成日期", "支撑单位", "支撑联系人", "联系电话", "生态伙伴", "标签", "状态", "更新时间"])
        for row in rows:
            writer.writerow([row["code"], row["title"], row["organization_name"], row["customer_name"], row["industry"], row["ai_scene"], row["region"], row["key_technologies"], row["introduction"], row["pain_points"], row["solution"], row["outcomes"], row["amount"], row["completed_date"], row["support_units"], row["support_contact"], row["support_phone"], row["partner_names"], row["tags"], row["status"], row["updated_at"]])
        audit("export", "excellent_case", detail=f"导出{len(rows)}条")
        get_db().commit()
        filename = f"优秀案例_{date.today():%Y%m%d}.csv"
        return Response(output.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})

    @app.route("/partners")
    @login_required
    def partners():
        db = get_db()
        filters, params = [], []
        if g.user["role"] != "city":
            filters.append("(p.review_status='已发布' OR p.created_by=?)")
            params.append(g.user["id"])
        q = request.args.get("q", "").strip()
        if q:
            filters.append("(p.name LIKE ? OR p.capability_intro LIKE ? OR p.products LIKE ?)")
            params.extend([f"%{q}%"] * 3)
        for field in ("partner_type", "location", "cooperation_status", "partner_level", "review_status"):
            value = request.args.get(field, "").strip()
            if value:
                filters.append(f"p.{field}=?")
                params.append(value)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        rows = db.execute(
            f"""SELECT p.*,COUNT(DISTINCT pr.id) project_count,COUNT(DISTINCT cp.case_id) case_count
                 FROM ecosystem_partners p LEFT JOIN partner_projects pr ON pr.partner_id=p.id
                 LEFT JOIN case_partners cp ON cp.partner_id=p.id {where}
                 GROUP BY p.id ORDER BY (p.review_status='已发布') DESC,(p.cooperation_status='合作中') DESC,p.updated_at DESC""",
            params,
        ).fetchall()
        locations = db.execute("SELECT DISTINCT location FROM ecosystem_partners WHERE location!='' ORDER BY location").fetchall()
        stats = db.execute("SELECT COUNT(*) total,SUM(review_status='已发布') published,SUM(cooperation_status='合作中') cooperating FROM ecosystem_partners").fetchone()
        return render_template("partners.html", partners=rows, locations=locations, stats=stats)

    @app.route("/partners/new", methods=["GET", "POST"])
    @login_required
    def partner_new():
        db = get_db()
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            intro = request.form.get("capability_intro", "").strip()
            if not name or not intro:
                flash("请填写伙伴名称和能力介绍", "error")
                return partner_form_context(dict(request.form))
            website = request.form.get("website", "").strip()
            if not valid_url(website):
                flash("官网地址需要以 http:// 或 https:// 开头", "error")
                return partner_form_context(dict(request.form))
            try:
                attachment, attachment_name = save_upload(request.files.get("attachment"), "partner-files", DOCUMENT_EXTENSIONS)
            except ValueError as error:
                flash(str(error), "error")
                return partner_form_context(dict(request.form))
            review_status = request.form.get("review_status", "待审核")
            if g.user["role"] != "city" and review_status not in {"草稿", "待审核"}:
                review_status = "待审核"
            cur = db.execute(
                """INSERT INTO ecosystem_partners(name,short_name,partner_type,location,address,contact_name,contact_phone,wechat,email,website,capability_intro,products,ai_scenes,industries,service_regions,cooperation_status,partner_level,review_status,remarks,attachment,attachment_original_name,created_by)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (name, request.form.get("short_name", "").strip(), request.form.get("partner_type", "其他"), request.form.get("location", "").strip(), request.form.get("address", "").strip(), request.form.get("contact_name", "").strip(), request.form.get("contact_phone", "").strip(), request.form.get("wechat", "").strip(), request.form.get("email", "").strip(), website, intro, request.form.get("products", "").strip(), request.form.get("ai_scenes", "").strip(), request.form.get("industries", "").strip(), request.form.get("service_regions", "").strip(), request.form.get("cooperation_status", "待对接"), request.form.get("partner_level", "储备"), review_status, request.form.get("remarks", "").strip(), attachment, attachment_name, g.user["id"]),
            )
            audit("create", "ecosystem_partner", cur.lastrowid, name)
            db.commit()
            flash("生态伙伴已创建", "success")
            return redirect(url_for("partner_detail", partner_id=cur.lastrowid))
        return partner_form_context({})

    @app.route("/partners/<int:partner_id>")
    @login_required
    def partner_detail(partner_id):
        partner = partner_row(partner_id)
        db = get_db()
        projects = db.execute("SELECT pr.*,c.title case_title FROM partner_projects pr LEFT JOIN excellent_cases c ON c.id=pr.case_id WHERE pr.partner_id=? ORDER BY pr.project_date DESC,pr.id DESC", (partner_id,)).fetchall()
        cases_linked = db.execute("SELECT c.id,c.title,c.status FROM excellent_cases c JOIN case_partners cp ON cp.case_id=c.id WHERE cp.partner_id=? ORDER BY c.updated_at DESC", (partner_id,)).fetchall()
        return render_template("partner_detail.html", partner=partner, projects=projects, cases_linked=cases_linked, can_edit=editable_partner(partner))

    @app.route("/partners/<int:partner_id>/edit", methods=["GET", "POST"])
    @login_required
    def partner_edit(partner_id):
        partner = partner_row(partner_id)
        if not editable_partner(partner):
            abort(403)
        db = get_db()
        if request.method == "POST":
            name = request.form.get("name", "").strip(); intro = request.form.get("capability_intro", "").strip()
            if not name or not intro:
                flash("请填写伙伴名称和能力介绍", "error")
                return partner_form_context(dict(request.form), partner)
            website = request.form.get("website", "").strip()
            if not valid_url(website):
                flash("官网地址需要以 http:// 或 https:// 开头", "error")
                return partner_form_context(dict(request.form), partner)
            try:
                attachment, attachment_name = save_upload(request.files.get("attachment"), "partner-files", DOCUMENT_EXTENSIONS)
            except ValueError as error:
                flash(str(error), "error")
                return partner_form_context(dict(request.form), partner)
            review_status = request.form.get("review_status", partner["review_status"])
            if g.user["role"] != "city" and review_status not in {"草稿", "待审核"}:
                review_status = "待审核"
            db.execute(
                """UPDATE ecosystem_partners SET name=?,short_name=?,partner_type=?,location=?,address=?,contact_name=?,contact_phone=?,wechat=?,email=?,website=?,capability_intro=?,products=?,ai_scenes=?,industries=?,service_regions=?,cooperation_status=?,partner_level=?,review_status=?,remarks=?,attachment=?,attachment_original_name=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (name, request.form.get("short_name", "").strip(), request.form.get("partner_type", "其他"), request.form.get("location", "").strip(), request.form.get("address", "").strip(), request.form.get("contact_name", "").strip(), request.form.get("contact_phone", "").strip(), request.form.get("wechat", "").strip(), request.form.get("email", "").strip(), website, intro, request.form.get("products", "").strip(), request.form.get("ai_scenes", "").strip(), request.form.get("industries", "").strip(), request.form.get("service_regions", "").strip(), request.form.get("cooperation_status", "待对接"), request.form.get("partner_level", "储备"), review_status, request.form.get("remarks", "").strip(), attachment or partner["attachment"], attachment_name or partner["attachment_original_name"], partner_id),
            )
            audit("edit", "ecosystem_partner", partner_id, name)
            db.commit()
            flash("伙伴信息已更新", "success")
            return redirect(url_for("partner_detail", partner_id=partner_id))
        return partner_form_context(dict(partner), partner)

    @app.post("/partners/<int:partner_id>/status")
    @city_required
    def partner_status(partner_id):
        partner_row(partner_id)
        status = request.form.get("review_status")
        if status not in PARTNER_REVIEW_STATUSES:
            abort(400)
        db = get_db(); db.execute("UPDATE ecosystem_partners SET review_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, partner_id))
        audit("change_status", "ecosystem_partner", partner_id, status); db.commit()
        flash(f"伙伴资料状态已更新为“{status}”", "success")
        return redirect(url_for("partner_detail", partner_id=partner_id))

    @app.post("/partners/<int:partner_id>/delete")
    @city_required
    def partner_delete(partner_id):
        partner = partner_row(partner_id); db = get_db()
        db.execute("DELETE FROM ecosystem_partners WHERE id=?", (partner_id,))
        audit("delete", "ecosystem_partner", partner_id, partner["name"]); db.commit()
        flash("伙伴资料已删除，已上传文件暂予保留以便恢复", "warning")
        return redirect(url_for("partners"))

    @app.route("/partners/export")
    @city_required
    def partners_export():
        rows = get_db().execute("SELECT * FROM ecosystem_partners ORDER BY updated_at DESC").fetchall()
        output = io.StringIO(); output.write("\ufeff"); writer = csv.writer(output)
        writer.writerow(["伙伴名称", "简称", "类型", "所在地", "地址", "联系人", "电话", "微信", "邮箱", "官网", "能力介绍", "产品能力", "AI场景", "行业", "服务区域", "合作状态", "伙伴等级", "审核状态", "备注", "更新时间"])
        for row in rows:
            writer.writerow([row["name"], row["short_name"], row["partner_type"], row["location"], row["address"], row["contact_name"], row["contact_phone"], row["wechat"], row["email"], row["website"], row["capability_intro"], row["products"], row["ai_scenes"], row["industries"], row["service_regions"], row["cooperation_status"], row["partner_level"], row["review_status"], row["remarks"], row["updated_at"]])
        audit("export", "ecosystem_partner", detail=f"导出{len(rows)}条"); get_db().commit()
        filename = f"生态伙伴库_{date.today():%Y%m%d}.csv"
        return Response(output.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})

    @app.route("/partners/<int:partner_id>/projects/new", methods=["GET", "POST"])
    @city_required
    def partner_project_new(partner_id):
        partner = partner_row(partner_id); db = get_db()
        cases_available = db.execute("SELECT id,title FROM excellent_cases ORDER BY updated_at DESC").fetchall()
        if request.method == "POST":
            name = request.form.get("project_name", "").strip()
            if not name:
                flash("请填写项目名称", "error")
            else:
                cur = db.execute(
                    "INSERT INTO partner_projects(partner_id,project_name,customer_name,amount,project_date,status,summary,case_id,created_by) VALUES (?,?,?,?,?,?,?,?,?)",
                    (partner_id, name, request.form.get("customer_name", "").strip(), safe_float(request.form.get("amount")), request.form.get("project_date") or None, request.form.get("status", "线索"), request.form.get("summary", "").strip(), request.form.get("case_id", type=int) or None, g.user["id"]),
                )
                audit("create", "partner_project", cur.lastrowid, name); db.commit()
                flash("合作项目已添加", "success")
                return redirect(url_for("partner_detail", partner_id=partner_id))
        return render_template("project_form.html", partner=partner, cases_available=cases_available, data=dict(request.form))
