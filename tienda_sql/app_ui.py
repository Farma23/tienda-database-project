from flask import Flask, render_template, request, redirect, url_for, flash
import os, oracledb

# =========================
# Configuración de BD
# =========================
DB_USER = os.getenv("ORACLE_USER", "jp")
DB_PASS = os.getenv("ORACLE_PASS", "Welcome01")
DB_DSN  = os.getenv("ORACLE_DSN",  "192.168.1.5:1521/orcl")

# Pool con min=0 para que la app arranque aunque la BD no esté lista
pool = oracledb.create_pool(user=DB_USER, password=DB_PASS, dsn=DB_DSN, min=0, max=16, increment=1)

# Rutas absolutas para templates y estáticos
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR    = os.path.join(BASE_DIR, "static")

app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)
app.secret_key = "cambia-esta-clave-en-produccion"  # requerido para flash()

# =========================
# Utilidades
# =========================
def q_uno(sql, params=None):
    with pool.acquire() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            return cur.fetchone()

def q_todos(sql, params=None):
    with pool.acquire() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

def ejecutar_plsql(plsql, params=None):
    with pool.acquire() as conn:
        with conn.cursor() as cur:
            cur.execute(plsql, params or {})
        conn.commit()

# Helpers FK (listas para selects)
def _clientes():   return q_todos("SELECT ClienteID, Nombre FROM Clientes ORDER BY ClienteID")
def _empleados():  return q_todos("SELECT EmpleadoID, Nombre FROM Empleados ORDER BY EmpleadoID")
def _usuarios():   return q_todos("SELECT UsuarioID, NombreUsuario FROM Usuarios ORDER BY UsuarioID")
def _categorias(): return q_todos("SELECT CategoriaID, Nombre FROM Categorias ORDER BY CategoriaID")
def _proveedores():return q_todos("SELECT ProveedorID, Nombre FROM Proveedores ORDER BY ProveedorID")
def _productos():  return q_todos("SELECT ProductoID, Nombre FROM Productos ORDER BY ProductoID")
def _ventas():     return q_todos("SELECT VentaID FROM Ventas ORDER BY VentaID")
def _pedidos():    return q_todos("SELECT PedidoID FROM PedidosProveedor ORDER BY PedidoID")

# =========================
# Diagnóstico
# =========================
@app.get("/ping")
def ping():
    return "pong"

@app.get("/salud")
def salud():
    try:
        row = q_uno("SELECT 1 FROM dual")
        return {"ok": True, "db": row and row[0] == 1, "dsn": DB_DSN}
    except Exception as e:
        return {"ok": False, "error": str(e), "dsn": DB_DSN}, 500

# =========================
# Panel (consultas con funciones)
# =========================
@app.get("/ui")
def ui_index():
    return render_template("index.html")

@app.get("/ui/cliente")
def ui_panel_cliente():
    try:
        cid = request.args.get("cliente_id", type=int)
        nombre = q_uno("SELECT fn_nombre_cliente(:id) FROM dual", {"id": cid})
        nombre = None if not nombre else nombre[0]
        return render_template("index.html", cliente={"cliente_id": cid, "nombre": nombre})
    except Exception as e:
        return render_template("index.html", error=str(e))

@app.get("/ui/venta")
def ui_panel_venta():
    try:
        vid = request.args.get("venta_id", type=int)
        total = q_uno("SELECT fn_total_venta(:id) FROM dual", {"id": vid})
        total = 0 if not total else float(total[0] or 0)
        return render_template("index.html", venta={"venta_id": vid, "total": total})
    except Exception as e:
        return render_template("index.html", error=str(e))

@app.get("/ui/descuento")
def ui_panel_descuento():
    try:
        cid = request.args.get("cliente_id", type=int)
        total = request.args.get("total", type=float)
        val = q_uno("SELECT fn_descuento_cliente(:cid, :tot) FROM dual", {"cid": cid, "tot": total})
        val = 0 if not val else float(val[0] or 0)
        return render_template("index.html", descuento={"cliente_id": cid, "total_original": total, "total_con_descuento": val})
    except Exception as e:
        return render_template("index.html", error=str(e))

@app.get("/ui/precio-promedio")
def ui_panel_promedio():
    try:
        prom = q_uno("SELECT fn_precio_promedio_productos FROM dual")
        prom = 0 if not prom else float(prom[0] or 0)
        return render_template("index.html", promedio=prom)
    except Exception as e:
        return render_template("index.html", error=str(e))

# ============================================================
# CRUD: CLIENTES (pkg_clientes) + dependencias: Ventas, AuditoriaClientes
# ============================================================
@app.get("/ui/clientes")
def clientes_listar():
    clientes = q_todos("""
        SELECT
          c.ClienteID, c.Nombre, c.Telefono, c.Correo, c.FechaRegistro,
          (SELECT COUNT(*) FROM Ventas v WHERE v.ClienteID = c.ClienteID) AS VentasCount,
          (SELECT COUNT(*) FROM AuditoriaClientes a WHERE a.ClienteID = c.ClienteID) AS AuditoriaCount
        FROM Clientes c
        ORDER BY c.ClienteID
    """)
    return render_template("clientes.html", clientes=clientes, modo="listar")

@app.post("/ui/clientes/crear")
def clientes_crear():
    nombre   = (request.form.get("nombre") or "").strip()
    telefono = (request.form.get("telefono") or "").strip()
    correo   = (request.form.get("correo") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error")
        return redirect(url_for("clientes_listar"))
    ejecutar_plsql("BEGIN pkg_clientes.CrearCliente(:p_nombre, :p_telefono, :p_correo); END;",
                   {"p_nombre": nombre, "p_telefono": telefono, "p_correo": correo})
    flash("Cliente creado correctamente.", "ok")
    return redirect(url_for("clientes_listar"))

@app.get("/ui/clientes/<int:cliente_id>/editar")
def clientes_editar_form(cliente_id: int):
    row = q_uno("SELECT ClienteID, Nombre, Telefono, Correo FROM Clientes WHERE ClienteID = :id", {"id": cliente_id})
    if not row:
        flash("Cliente no encontrado.", "error")
        return redirect(url_for("clientes_listar"))
    cliente = {"CLIENTEID": row[0], "NOMBRE": row[1], "TELEFONO": row[2], "CORREO": row[3]}
    return render_template("clientes.html", modo="editar", cliente=cliente)

@app.post("/ui/clientes/<int:cliente_id>/actualizar")
def clientes_actualizar(cliente_id: int):
    nombre   = (request.form.get("nombre") or "").strip()
    telefono = (request.form.get("telefono") or "").strip()
    correo   = (request.form.get("correo") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error")
        return redirect(url_for("clientes_editar_form", cliente_id=cliente_id))
    ejecutar_plsql("BEGIN pkg_clientes.ActualizarCliente(:p_id, :p_nombre, :p_tel, :p_correo); END;",
                   {"p_id": cliente_id, "p_nombre": nombre, "p_tel": telefono, "p_correo": correo})
    flash("Cliente actualizado correctamente.", "ok")
    return redirect(url_for("clientes_listar"))

@app.post("/ui/clientes/<int:cliente_id>/eliminar")
def clientes_eliminar(cliente_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_clientes.EliminarCliente(:p_id); END;", {"p_id": cliente_id})
        flash("Cliente eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: existen registros relacionados (ventas o auditoría).", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("clientes_listar"))

# ============================================================
# CRUD: EMPLEADOS (pkg_empleados) + dependencias: Ventas
# ============================================================
@app.get("/ui/empleados")
def empleados_listar():
    empleados = q_todos("""
        SELECT
          e.EmpleadoID, e.Nombre, e.Cargo,
          (SELECT COUNT(*) FROM Ventas v WHERE v.EmpleadoID = e.EmpleadoID) AS VentasCount
        FROM Empleados e
        ORDER BY e.EmpleadoID
    """)
    return render_template("empleados.html", empleados=empleados, modo="listar")

@app.post("/ui/empleados/crear")
def empleados_crear():
    nombre = (request.form.get("nombre") or "").strip()
    cargo  = (request.form.get("cargo") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error")
        return redirect(url_for("empleados_listar"))
    ejecutar_plsql("BEGIN pkg_empleados.CrearEmpleado(:p_nombre, :p_cargo); END;",
                   {"p_nombre": nombre, "p_cargo": cargo})
    flash("Empleado creado correctamente.", "ok")
    return redirect(url_for("empleados_listar"))

@app.get("/ui/empleados/<int:empleado_id>/editar")
def empleados_editar_form(empleado_id: int):
    row = q_uno("SELECT EmpleadoID, Nombre, Cargo FROM Empleados WHERE EmpleadoID = :id",
                {"id": empleado_id})
    if not row:
        flash("Empleado no encontrado.", "error")
        return redirect(url_for("empleados_listar"))
    empleado = {"EMPLEADOID": row[0], "NOMBRE": row[1], "CARGO": row[2]}
    return render_template("empleados.html", modo="editar", empleado=empleado)

@app.post("/ui/empleados/<int:empleado_id>/actualizar")
def empleados_actualizar(empleado_id: int):
    nombre = (request.form.get("nombre") or "").strip()
    cargo  = (request.form.get("cargo") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error")
        return redirect(url_for("empleados_editar_form", empleado_id=empleado_id))
    ejecutar_plsql("BEGIN pkg_empleados.ActualizarEmpleado(:p_id, :p_nombre, :p_cargo); END;",
                   {"p_id": empleado_id, "p_nombre": nombre, "p_cargo": cargo})
    flash("Empleado actualizado correctamente.", "ok")
    return redirect(url_for("empleados_listar"))

@app.post("/ui/empleados/<int:empleado_id>/eliminar")
def empleados_eliminar(empleado_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_empleados.EliminarEmpleado(:p_id); END;", {"p_id": empleado_id})
        flash("Empleado eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: el empleado tiene ventas asociadas.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("empleados_listar"))

# ============================================================
# CRUD: USUARIOS (pkg_usuarios) + dependencias: (ninguna directa aquí)
#   FK Usuarios(EmpleadoID) → Empleados
# ============================================================
@app.get("/ui/usuarios")
def usuarios_listar():
    usuarios = q_todos("""
        SELECT u.UsuarioID, u.EmpleadoID, u.NombreUsuario, u.Contrasena, u.Rol,
               (SELECT Nombre FROM Empleados e WHERE e.EmpleadoID = u.EmpleadoID) AS EmpleadoNombre
        FROM Usuarios u
        ORDER BY u.UsuarioID
    """)
    return render_template("usuarios.html", usuarios=usuarios, empleados=_empleados(), modo="listar")

@app.post("/ui/usuarios/crear")
def usuarios_crear():
    empleado_id   = request.form.get("empleado_id", type=int)
    nombreusuario = (request.form.get("nombreusuario") or "").strip()
    contrasena    = (request.form.get("contrasena") or "").strip()
    rol           = (request.form.get("rol") or "").strip()
    if not nombreusuario:
        flash("El nombre de usuario es obligatorio.", "error"); return redirect(url_for("usuarios_listar"))
    ejecutar_plsql("BEGIN pkg_usuarios.CrearUsuario(:e,:u,:p,:r); END;",
                   {"e": empleado_id, "u": nombreusuario, "p": contrasena, "r": rol})
    flash("Usuario creado correctamente.", "ok")
    return redirect(url_for("usuarios_listar"))

@app.get("/ui/usuarios/<int:usuario_id>/editar")
def usuarios_editar_form(usuario_id: int):
    row = q_uno("SELECT UsuarioID, EmpleadoID, NombreUsuario, Contrasena, Rol FROM Usuarios WHERE UsuarioID = :id", {"id": usuario_id})
    if not row:
        flash("Usuario no encontrado.", "error"); return redirect(url_for("usuarios_listar"))
    usuario = {"USUARIOID": row[0], "EMPLEADOID": row[1], "NOMBREUSUARIO": row[2], "CONTRASENA": row[3], "ROL": row[4]}
    return render_template("usuarios.html", modo="editar", usuario=usuario, empleados=_empleados())

@app.post("/ui/usuarios/<int:usuario_id>/actualizar")
def usuarios_actualizar(usuario_id: int):
    empleado_id   = request.form.get("empleado_id", type=int)
    nombreusuario = (request.form.get("nombreusuario") or "").strip()
    contrasena    = (request.form.get("contrasena") or "").strip()
    rol           = (request.form.get("rol") or "").strip()
    if not nombreusuario:
        flash("El nombre de usuario es obligatorio.", "error")
        return redirect(url_for("usuarios_editar_form", usuario_id=usuario_id))
    ejecutar_plsql("BEGIN pkg_usuarios.ActualizarUsuario(:id,:u,:p,:r); END;",
                   {"id": usuario_id, "u": nombreusuario, "p": contrasena, "r": rol})
    flash("Usuario actualizado correctamente.", "ok")
    return redirect(url_for("usuarios_listar"))

@app.post("/ui/usuarios/<int:usuario_id>/eliminar")
def usuarios_eliminar(usuario_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_usuarios.EliminarUsuario(:id); END;", {"id": usuario_id})
        flash("Usuario eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar el usuario por restricciones de integridad.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("usuarios_listar"))

# ============================================================
# CRUD: CATEGORÍAS (pkg_categorias) + dependencias: Productos
# ============================================================
@app.get("/ui/categorias")
def categorias_listar():
    filas = q_todos("""
        SELECT c.CategoriaID, c.Nombre,
               (SELECT COUNT(*) FROM Productos p WHERE p.CategoriaID = c.CategoriaID) AS ProductosCount
        FROM Categorias c
        ORDER BY c.CategoriaID
    """)
    return render_template("categorias.html", categorias=filas, modo="listar")

@app.post("/ui/categorias/crear")
def categorias_crear():
    nombre = (request.form.get("nombre") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("categorias_listar"))
    ejecutar_plsql("BEGIN pkg_categorias.CrearCategoria(:n); END;", {"n": nombre})
    flash("Categoría creada correctamente.", "ok"); return redirect(url_for("categorias_listar"))

@app.get("/ui/categorias/<int:categoria_id>/editar")
def categorias_editar_form(categoria_id: int):
    row = q_uno("SELECT CategoriaID, Nombre FROM Categorias WHERE CategoriaID = :id", {"id": categoria_id})
    if not row:
        flash("Categoría no encontrada.", "error"); return redirect(url_for("categorias_listar"))
    cat = {"CATEGORIAID": row[0], "NOMBRE": row[1]}
    return render_template("categorias.html", modo="editar", categoria=cat)

@app.post("/ui/categorias/<int:categoria_id>/actualizar")
def categorias_actualizar(categoria_id: int):
    nombre = (request.form.get("nombre") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("categorias_editar_form", categoria_id=categoria_id))
    ejecutar_plsql("BEGIN pkg_categorias.ActualizarCategoria(:id,:n); END;", {"id": categoria_id, "n": nombre})
    flash("Categoría actualizada correctamente.", "ok"); return redirect(url_for("categorias_listar"))

@app.post("/ui/categorias/<int:categoria_id>/eliminar")
def categorias_eliminar(categoria_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_categorias.EliminarCategoria(:id); END;", {"id": categoria_id})
        flash("Categoría eliminada.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: hay productos asociados.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("categorias_listar"))

# ============================================================
# CRUD: PROVEEDORES (pkg_proveedores) + dependencias: Productos, PedidosProveedor
# ============================================================
@app.get("/ui/proveedores")
def proveedores_listar():
    filas = q_todos("""
        SELECT pr.ProveedorID, pr.Nombre, pr.Telefono, pr.Direccion,
               (SELECT COUNT(*) FROM Productos p WHERE p.ProveedorID = pr.ProveedorID) AS ProductosCount,
               (SELECT COUNT(*) FROM PedidosProveedor pe WHERE pe.ProveedorID = pr.ProveedorID) AS PedidosCount
        FROM Proveedores pr
        ORDER BY pr.ProveedorID
    """)
    return render_template("proveedores.html", proveedores=filas, modo="listar")

@app.post("/ui/proveedores/crear")
def proveedores_crear():
    nombre = (request.form.get("nombre") or "").strip()
    telefono = (request.form.get("telefono") or "").strip()
    direccion = (request.form.get("direccion") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("proveedores_listar"))
    ejecutar_plsql("BEGIN pkg_proveedores.CrearProveedor(:n,:t,:d); END;",
                   {"n": nombre, "t": telefono, "d": direccion})
    flash("Proveedor creado correctamente.", "ok"); return redirect(url_for("proveedores_listar"))

@app.get("/ui/proveedores/<int:proveedor_id>/editar")
def proveedores_editar_form(proveedor_id: int):
    row = q_uno("SELECT ProveedorID, Nombre, Telefono, Direccion FROM Proveedores WHERE ProveedorID=:id", {"id": proveedor_id})
    if not row:
        flash("Proveedor no encontrado.", "error"); return redirect(url_for("proveedores_listar"))
    pr = {"PROVEEDORID": row[0], "NOMBRE": row[1], "TELEFONO": row[2], "DIRECCION": row[3]}
    return render_template("proveedores.html", modo="editar", proveedor=pr)

@app.post("/ui/proveedores/<int:proveedor_id>/actualizar")
def proveedores_actualizar(proveedor_id: int):
    nombre = (request.form.get("nombre") or "").strip()
    telefono = (request.form.get("telefono") or "").strip()
    direccion = (request.form.get("direccion") or "").strip()
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("proveedores_editar_form", proveedor_id=proveedor_id))
    ejecutar_plsql("BEGIN pkg_proveedores.ActualizarProveedor(:id,:n,:t,:d); END;",
                   {"id": proveedor_id, "n": nombre, "t": telefono, "d": direccion})
    flash("Proveedor actualizado correctamente.", "ok"); return redirect(url_for("proveedores_listar"))

@app.post("/ui/proveedores/<int:proveedor_id>/eliminar")
def proveedores_eliminar(proveedor_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_proveedores.EliminarProveedor(:id); END;", {"id": proveedor_id})
        flash("Proveedor eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: hay productos o pedidos asociados.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("proveedores_listar"))

# ============================================================
# CRUD: PRODUCTOS (pkg_productos) + dependencias: DetalleVenta, Inventario
# ============================================================
@app.get("/ui/productos")
def productos_listar():
    productos = q_todos("""
        SELECT
          p.ProductoID, p.Nombre, p.Precio, p.Stock, p.CategoriaID, p.ProveedorID,
          (SELECT COUNT(*) FROM DetalleVenta dv WHERE dv.ProductoID = p.ProductoID) AS DetalleCount,
          (SELECT COUNT(*) FROM Inventario i   WHERE i.ProductoID   = p.ProductoID) AS InventarioCount
        FROM Productos p
        ORDER BY p.ProductoID
    """)
    return render_template("productos.html", productos=productos,
                           categorias=_categorias(), proveedores=_proveedores(), modo="listar")

@app.post("/ui/productos/crear")
def productos_crear():
    nombre = (request.form.get("nombre") or "").strip()
    precio = request.form.get("precio", type=float)
    stock  = request.form.get("stock", type=int)
    categoria_id = request.form.get("categoria_id", type=int)
    proveedor_id = request.form.get("proveedor_id", type=int)
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("productos_listar"))
    ejecutar_plsql("BEGIN pkg_productos.CrearProducto(:n,:p,:s,:c,:pr); END;",
                   {"n": nombre, "p": precio, "s": stock, "c": categoria_id, "pr": proveedor_id})
    flash("Producto creado correctamente.", "ok"); return redirect(url_for("productos_listar"))

@app.get("/ui/productos/<int:producto_id>/editar")
def productos_editar_form(producto_id: int):
    row = q_uno("""SELECT ProductoID, Nombre, Precio, Stock, CategoriaID, ProveedorID
                   FROM Productos WHERE ProductoID = :id""", {"id": producto_id})
    if not row:
        flash("Producto no encontrado.", "error"); return redirect(url_for("productos_listar"))
    prod = {"PRODUCTOID": row[0], "NOMBRE": row[1], "PRECIO": row[2], "STOCK": row[3],
            "CATEGORIAID": row[4], "PROVEEDORID": row[5]}
    return render_template("productos.html", modo="editar", producto=prod,
                           categorias=_categorias(), proveedores=_proveedores())

@app.post("/ui/productos/<int:producto_id>/actualizar")
def productos_actualizar(producto_id: int):
    nombre = (request.form.get("nombre") or "").strip()
    precio = request.form.get("precio", type=float)
    stock  = request.form.get("stock", type=int)
    categoria_id = request.form.get("categoria_id", type=int)
    proveedor_id = request.form.get("proveedor_id", type=int)
    if not nombre:
        flash("El nombre es obligatorio.", "error"); return redirect(url_for("productos_editar_form", producto_id=producto_id))
    ejecutar_plsql("BEGIN pkg_productos.ActualizarProducto(:id,:n,:p,:s,:c,:pr); END;",
                   {"id": producto_id, "n": nombre, "p": precio, "s": stock, "c": categoria_id, "pr": proveedor_id})
    flash("Producto actualizado correctamente.", "ok"); return redirect(url_for("productos_listar"))

@app.post("/ui/productos/<int:producto_id>/eliminar")
def productos_eliminar(producto_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_productos.EliminarProducto(:id); END;", {"id": producto_id})
        flash("Producto eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: el producto tiene movimientos relacionados (detalle de venta o inventario).", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("productos_listar"))

@app.get("/ui/productos/bajo-stock")
def productos_bajo_stock():
    filas = q_todos("SELECT * FROM vw_productos_bajo_stock ORDER BY Stock ASC")
    return render_template("productos.html", productos=filas,
                           categorias=_categorias(), proveedores=_proveedores(),
                           modo="listar", bajo_stock=True)

# ============================================================
# CRUD: INVENTARIO (pkg_inventario) + dep: Productos (FK)
# ============================================================
@app.get("/ui/inventario")
def inventario_listar():
    movs = q_todos("""
        SELECT i.InventarioID, i.ProductoID, i.TipoMovimiento, i.Cantidad, i.Observaciones,
               (SELECT Nombre FROM Productos p WHERE p.ProductoID = i.ProductoID) AS ProductoNombre
        FROM Inventario i
        ORDER BY i.InventarioID
    """)
    return render_template("inventario.html", movimientos=movs, productos=_productos(), modo="listar")

@app.post("/ui/inventario/crear")
def inventario_crear():
    productoid = request.form.get("producto_id", type=int)
    tipomov    = (request.form.get("tipo") or "").strip()
    cantidad   = request.form.get("cantidad", type=float)
    obs        = (request.form.get("obs") or "").strip()
    ejecutar_plsql("BEGIN pkg_inventario.CrearMovimiento(:pr,:t,:c,:o); END;",
                   {"pr": productoid, "t": tipomov, "c": cantidad, "o": obs})
    flash("Movimiento creado.", "ok"); return redirect(url_for("inventario_listar"))

@app.get("/ui/inventario/<int:inventario_id>/editar")
def inventario_editar_form(inventario_id: int):
    row = q_uno("SELECT InventarioID, ProductoID, TipoMovimiento, Cantidad, Observaciones FROM Inventario WHERE InventarioID=:id",
                {"id": inventario_id})
    if not row:
        flash("Movimiento no encontrado.", "error"); return redirect(url_for("inventario_listar"))
    mov = {"INVENTARIOID": row[0], "PRODUCTOID": row[1], "TIPOMOVIMIENTO": row[2], "CANTIDAD": row[3], "OBSERVACIONES": row[4]}
    return render_template("inventario.html", modo="editar", movimiento=mov, productos=_productos())

@app.post("/ui/inventario/<int:inventario_id>/actualizar")
def inventario_actualizar(inventario_id: int):
    productoid = request.form.get("producto_id", type=int)
    tipomov    = (request.form.get("tipo") or "").strip()
    cantidad   = request.form.get("cantidad", type=float)
    obs        = (request.form.get("obs") or "").strip()
    ejecutar_plsql("BEGIN pkg_inventario.ActualizarMovimiento(:id,:t,:c,:o); END;",
                   {"id": inventario_id, "t": tipomov, "c": cantidad, "o": obs})
    flash("Movimiento actualizado.", "ok"); return redirect(url_for("inventario_listar"))

@app.post("/ui/inventario/<int:inventario_id>/eliminar")
def inventario_eliminar(inventario_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_inventario.EliminarMovimiento(:id); END;", {"id": inventario_id})
        flash("Movimiento eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar el movimiento por restricciones de integridad.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("inventario_listar"))

# ============================================================
# CRUD: VENTAS (pkg_ventas) + dependencias: DetalleVenta
# ============================================================
@app.get("/ui/ventas")
def ventas_listar():
    filas = q_todos("""
        SELECT v.VentaID, v.ClienteID, v.EmpleadoID, v.Total,
               (SELECT Nombre FROM Clientes c WHERE c.ClienteID = v.ClienteID) AS ClienteNombre,
               (SELECT Nombre FROM Empleados e WHERE e.EmpleadoID = v.EmpleadoID) AS EmpleadoNombre,
               (SELECT COUNT(*) FROM DetalleVenta d WHERE d.VentaID = v.VentaID) AS DetalleCount
        FROM Ventas v
        ORDER BY v.VentaID
    """)
    return render_template("ventas.html", ventas=filas, clientes=_clientes(), empleados=_empleados(), modo="listar")

@app.post("/ui/ventas/crear")
def ventas_crear():
    cliente_id  = request.form.get("cliente_id", type=int)
    empleado_id = request.form.get("empleado_id", type=int)
    total       = request.form.get("total", type=float) or 0
    ejecutar_plsql("BEGIN pkg_ventas.CrearVenta(:c,:e,:t); END;",
                   {"c": cliente_id, "e": empleado_id, "t": total})
    flash("Venta creada.", "ok"); return redirect(url_for("ventas_listar"))

@app.get("/ui/ventas/<int:venta_id>/editar")
def ventas_editar_form(venta_id: int):
    row = q_uno("SELECT VentaID, ClienteID, EmpleadoID, Total FROM Ventas WHERE VentaID=:id", {"id": venta_id})
    if not row:
        flash("Venta no encontrada.", "error"); return redirect(url_for("ventas_listar"))
    v = {"VENTAID": row[0], "CLIENTEID": row[1], "EMPLEADOID": row[2], "TOTAL": row[3]}
    return render_template("ventas.html", modo="editar", venta=v, clientes=_clientes(), empleados=_empleados())

@app.post("/ui/ventas/<int:venta_id>/actualizar")
def ventas_actualizar(venta_id: int):
    cliente_id  = request.form.get("cliente_id", type=int)
    empleado_id = request.form.get("empleado_id", type=int)
    total       = request.form.get("total", type=float) or 0
    ejecutar_plsql("BEGIN pkg_ventas.ActualizarVenta(:id,:c,:e,:t); END;",
                   {"id": venta_id, "c": cliente_id, "e": empleado_id, "t": total})
    flash("Venta actualizada.", "ok"); return redirect(url_for("ventas_listar"))

@app.post("/ui/ventas/<int:venta_id>/eliminar")
def ventas_eliminar(venta_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_ventas.EliminarVenta(:id); END;", {"id": venta_id})
        flash("Venta eliminada.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar: hay detalles asociados.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("ventas_listar"))

# ============================================================
# CRUD: DETALLEVENTA (pkg_detalleventa) + dep: Ventas, Productos
# ============================================================
@app.get("/ui/detalles")
def detalles_listar():
    filas = q_todos("""
        SELECT d.DetalleID, d.VentaID, d.ProductoID, d.Cantidad, d.Subtotal,
               (SELECT Nombre FROM Productos p WHERE p.ProductoID = d.ProductoID) AS ProductoNombre
        FROM DetalleVenta d
        ORDER BY d.DetalleID
    """)
    return render_template("detalles.html", detalles=filas, ventas=_ventas(), productos=_productos(), modo="listar")

@app.post("/ui/detalles/crear")
def detalles_crear():
    venta_id   = request.form.get("venta_id", type=int)
    producto_id= request.form.get("producto_id", type=int)
    cantidad   = request.form.get("cantidad", type=float)
    subtotal   = request.form.get("subtotal", type=float)
    ejecutar_plsql("BEGIN pkg_detalleventa.CrearDetalle(:v,:p,:c,:s); END;",
                   {"v": venta_id, "p": producto_id, "c": cantidad, "s": subtotal})
    flash("Detalle creado.", "ok"); return redirect(url_for("detalles_listar"))

@app.get("/ui/detalles/<int:detalle_id>/editar")
def detalles_editar_form(detalle_id: int):
    row = q_uno("SELECT DetalleID, VentaID, ProductoID, Cantidad, Subtotal FROM DetalleVenta WHERE DetalleID=:id", {"id": detalle_id})
    if not row:
        flash("Detalle no encontrado.", "error"); return redirect(url_for("detalles_listar"))
    d = {"DETALLEID": row[0], "VENTAID": row[1], "PRODUCTOID": row[2], "CANTIDAD": row[3], "SUBTOTAL": row[4]}
    return render_template("detalles.html", modo="editar", detalle=d, ventas=_ventas(), productos=_productos())

@app.post("/ui/detalles/<int:detalle_id>/actualizar")
def detalles_actualizar(detalle_id: int):
    cantidad = request.form.get("cantidad", type=float)
    subtotal = request.form.get("subtotal", type=float)
    ejecutar_plsql("BEGIN pkg_detalleventa.ActualizarDetalle(:id,:c,:s); END;",
                   {"id": detalle_id, "c": cantidad, "s": subtotal})
    flash("Detalle actualizado.", "ok"); return redirect(url_for("detalles_listar"))

@app.post("/ui/detalles/<int:detalle_id>/eliminar")
def detalles_eliminar(detalle_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_detalleventa.EliminarDetalle(:id); END;", {"id": detalle_id})
        flash("Detalle eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar el detalle por restricciones de integridad.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("detalles_listar"))

# ============================================================
# CRUD: PEDIDOS A PROVEEDOR (pkg_pedidos) + dep: Proveedores
# ============================================================
@app.get("/ui/pedidos")
def pedidos_listar():
    filas = q_todos("""
        SELECT pe.PedidoID, pe.ProveedorID, pe.Estado,
               (SELECT Nombre FROM Proveedores pr WHERE pr.ProveedorID = pe.ProveedorID) AS ProveedorNombre
        FROM PedidosProveedor pe
        ORDER BY pe.PedidoID
    """)
    return render_template("pedidos.html", pedidos=filas, proveedores=_proveedores(), modo="listar")

@app.post("/ui/pedidos/crear")
def pedidos_crear():
    proveedor_id = request.form.get("proveedor_id", type=int)
    estado       = (request.form.get("estado") or "").strip()
    ejecutar_plsql("BEGIN pkg_pedidos.CrearPedido(:pr,:e); END;", {"pr": proveedor_id, "e": estado})
    flash("Pedido creado.", "ok"); return redirect(url_for("pedidos_listar"))

@app.get("/ui/pedidos/<int:pedido_id>/editar")
def pedidos_editar_form(pedido_id: int):
    row = q_uno("SELECT PedidoID, ProveedorID, Estado FROM PedidosProveedor WHERE PedidoID=:id", {"id": pedido_id})
    if not row:
        flash("Pedido no encontrado.", "error"); return redirect(url_for("pedidos_listar"))
    p = {"PEDIDOID": row[0], "PROVEEDORID": row[1], "ESTADO": row[2]}
    return render_template("pedidos.html", modo="editar", pedido=p, proveedores=_proveedores())

@app.post("/ui/pedidos/<int:pedido_id>/actualizar")
def pedidos_actualizar(pedido_id: int):
    estado = (request.form.get("estado") or "").strip()
    ejecutar_plsql("BEGIN pkg_pedidos.ActualizarPedido(:id,:e); END;", {"id": pedido_id, "e": estado})
    flash("Pedido actualizado.", "ok"); return redirect(url_for("pedidos_listar"))

@app.post("/ui/pedidos/<int:pedido_id>/eliminar")
def pedidos_eliminar(pedido_id: int):
    try:
        ejecutar_plsql("BEGIN pkg_pedidos.EliminarPedido(:id); END;", {"id": pedido_id})
        flash("Pedido eliminado.", "ok")
    except oracledb.IntegrityError:
        flash("No se puede eliminar el pedido por restricciones de integridad.", "error")
    except Exception as e:
        flash(f"Error al eliminar: {e}", "error")
    return redirect(url_for("pedidos_listar"))

# =========================
# Main
# =========================
if __name__ == "__main__":
    print("Usando DSN:", DB_DSN)
    print("Templates:", TEMPLATES_DIR)
    app.run(host="0.0.0.0", port=5001, debug=True)
