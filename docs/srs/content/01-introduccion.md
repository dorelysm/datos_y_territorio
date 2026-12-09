# Introducción {#sec:intro}

## Propósito

Esta especificación define qué debe hacer **Datos y territorio**. Está dirigida al equipo de desarrollo, a los mentores y jurados de los dos retos, y al equipo de prevención del riesgo que usaría la herramienta. Sigue la estructura de ISO/IEC/IEEE 29148 [@iso29148]. Cada requerimiento tiene un identificador estable, como @FR-001, y usa la forma «debe» para lo obligatorio.

## Alcance

Datos y territorio es una herramienta web que reúne en un mapa los inmuebles en zona de amenaza de Barranquilla, les asigna un puntaje y un nivel de riesgo con un modelo explicable y, a partir de ese resultado, propone un plan de prevención por zona: la medida recomendada, el orden de intervención y cuánto bajaría el riesgo si el plan se ejecuta.

La herramienta responde a dos retos con una misma base:

- **Hackatón Territorios Inteligentes, reto «Territorio Previene»** [@retoterritorios]: limpieza de datos, modelo de riesgo, mapa, plan por zona, indicadores, roles y privacidad.
- **Tether Caribe Hack 2026, reto QVAC «Sé tu propio Centro de Datos»** [@retoqvac]: inteligencia artificial con QVAC (en el servidor que la organización ofrece a los equipos) y una app de visitas de campo sin conexión sincronizada entre pares con Pears.

Cada necesidad en @sec:verificacion indica de qué reto proviene.

**Fuera de alcance:** procesamiento de imágenes satelitales o de drones, integración real con sistemas institucionales, uso de datos personales o teléfonos reales, diseños de ingeniería y presupuestos detallados.

> [!IMPORTANT]
> Todos los datos del sample son sintéticos. Los barrios, zonas, inmuebles, hogares y eventos son inventados y no representan ningún mapa oficial de amenaza de Barranquilla.

## Definiciones y abreviaturas {#sec:definiciones}

```{=glossary}
```

## Referencias

- ISO/IEC/IEEE 29148:2018, ingeniería de requerimientos [@iso29148].
- Ley 1523 de 2012, política nacional de gestión del riesgo de desastres [@ley1523].
- Ley 1581 de 2012, protección de datos personales [@ley1581].
- W3C, pautas de accesibilidad WCAG 2.2 [@wcag22].
- Documento del reto «Territorio Previene» y su sample de datos [@retoterritorios].
- Documento del reto QVAC by Tether [@retoqvac].
- Revisión de antecedentes y registro de fuentes del proyecto, en la carpeta de documentación del repositorio.

## Organización del documento

@sec:general describe el producto, los usuarios y su entorno. Los requerimientos están en @sec:funcionales (funcionales), @sec:nofuncionales (atributos de calidad) y @sec:interfaces (interfaces, datos y restricciones). @sec:verificacion resume los requerimientos y muestra la trazabilidad entre necesidades, requerimientos y pruebas.

> [!NOTE]
> Al hacer clic en un identificador como @NFR-009 se salta a la tarjeta del requerimiento.
