-- CLIENTES
INSERT INTO Clientes (Nombre, Telefono, Correo) VALUES ('Ana Pérez', '7000-0001', 'ana@example.com');
INSERT INTO Clientes (Nombre, Telefono, Correo) VALUES ('Luis Gómez', '7000-0002', 'luis@example.com');

-- EMPLEADOS
INSERT INTO Empleados (Nombre, Cargo) VALUES ('María Rojas', 'Vendedor');
INSERT INTO Empleados (Nombre, Cargo) VALUES ('Carlos Mora', 'Vendedor');

-- CATEGORÍAS
INSERT INTO Categorias (Nombre) VALUES ('Medicamentos');
INSERT INTO Categorias (Nombre) VALUES ('Cuidado Personal');

-- PROVEEDORES
INSERT INTO Proveedores (Nombre, Telefono, Direccion) VALUES ('Distribuidora Salud', '2222-1111', 'San José');
INSERT INTO Proveedores (Nombre, Telefono, Direccion) VALUES ('Farmacorp', '2222-2222', 'Heredia');

-- PRODUCTOS
INSERT INTO Productos (Nombre, Precio, Stock, CategoriaID, ProveedorID)
VALUES ('Paracetamol 500mg', 1200, 50, 1, 1);
INSERT INTO Productos (Nombre, Precio, Stock, CategoriaID, ProveedorID)
VALUES ('Shampoo Herbal 250ml', 3500, 20, 2, 2);

-- VENTA + DETALLE (usa tus funciones/triggers)
INSERT INTO Ventas (ClienteID, EmpleadoID, Total) VALUES (1, 1, 0);
-- Suponemos que la venta recién creada tiene ID 1 (si usas IDENTITY, confirma con SELECT MAX(VentaID) FROM Ventas;)
INSERT INTO DetalleVenta (VentaID, ProductoID, Cantidad, Subtotal) VALUES (1, 1, 2, fn_calcular_subtotal(2, 1200));
INSERT INTO DetalleVenta (VentaID, ProductoID, Cantidad, Subtotal) VALUES (1, 2, 1, fn_calcular_subtotal(1, 3500));

-- Actualiza el total de la venta con tu función
UPDATE Ventas SET Total = fn_total_venta(1) WHERE VentaID = 1;

COMMIT;
