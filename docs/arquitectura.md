# Arquitectura: ruta de datos e inferencia

Territorio Previene es una plataforma de prevención del riesgo por inundación y remoción en masa para Barranquilla. Limpia datos abiertos y una muestra sintética, calcula un puntaje de riesgo de 0 a 100 por inmueble, arma un plan de prevención por zona y lo muestra en una interfaz web con tres perfiles. La IA explica y consulta: no decide el riesgo. El puntaje, el nivel y el plan salen de la ecuación y las reglas del sistema. El modelo de lenguaje solo responde preguntas llamando a la API y traduce sus resultados a lenguaje sencillo.

Este documento es el entregable "diagrama de la ruta de datos e inferencia" del reto QVAC. Su fuente de diseño es `idea.md`, sección 9. La sección [Estado](#estado) separa lo que ya existe de lo que está planeado.

## Diagrama general

Las líneas punteadas y los bloques marcados "planeado" aún no existen. El recuadro "Datos de hogares" es la frontera de confianza: nada de lo que contiene sale hacia el servidor QVAC ni hacia la vista ciudadana.

```mermaid
flowchart TB
    subgraph ORIGEN["Datos de origen"]
        RAW["data/raw: muestra sintética y datos abiertos"]
        METEO["Open-Meteo: pronóstico de lluvia"]
    end

    subgraph PIPE["Preparación"]
        LIMP["pipeline/: limpieza"]
        PROC["data/processed: archivos limpios"]
        CARGA["api.carga: carga a la base"]
    end

    subgraph RAILWAY["Railway: solo servicio web y base de datos, sin inferencia"]
        API["API FastAPI y servidor de la interfaz"]
        subgraph DB["PostgreSQL con PostGIS"]
            FISICO["Zonas, cauces, eventos e inmuebles: atributos físicos"]
            subgraph HOG["Datos de hogares: nunca salen de la base"]
                HOGARES["Hogares y composición vulnerable, cifrados con Fernet"]
            end
        end
        RIESGO["Modelo de riesgo F1: puntaje 0 a 100, planeado"]
        PLAN["Plan de prevención F2, planeado"]
    end

    subgraph WEB["Interfaz React"]
        ANALISTA["Analista"]
        ADMIN["Administrador"]
        CIUDADANO["Vista ciudadana sin login"]
    end

    subgraph IA["Ruta de inferencia, planeada"]
        ATLAS["Atlas: asistente del analista"]
        QVAC["Servidor QVAC de la organización: qwen4-mtp, /v1/chat/completions con tool calls"]
        TOOLS["Herramientas: ranking_zonas, plan_zona, explicar_inmueble, meta_reduccion, costeo, alertas_lluvia"]
    end

    subgraph CAMPO["Ruta de campo"]
        APPC["App de campo Electron y Pear: técnico, sin conexión, almacén cifrado"]
        P2P["Red P2P: Autobase y Hyperswarm con cifrado Noise"]
        CENTRAL["Nodo central: indexador e ingesta"]
        HDRIVE["Hyperdrive de solo lectura: capas públicas"]
    end

    RAW --> LIMP --> PROC --> CARGA --> DB
    DB --> RIESGO --> PLAN
    RIESGO --> DB
    PLAN --> DB
    DB <--> API
    API <-->|"HTTPS"| WEB
    ADMIN -->|"carga de datos nuevos"| API

    ANALISTA -->|"pregunta"| ATLAS
    ATLAS --> API
    API -->|"mensajes y definición de herramientas"| QVAC
    QVAC -->|"solicitud de tool call"| API
    API --> TOOLS
    TOOLS -->|"solo datos físicos y agregados"| API
    METEO -.->|"pronóstico"| TOOLS

    APPC <-->|"sin internet: sincroniza entre pares"| P2P
    P2P <--> CENTRAL
    CENTRAL -->|"POST /api/campo/visitas con token"| API
    API -->|"visitas actualizan inmuebles y marcan recálculo"| DB
    CENTRAL --> HDRIVE
    API -->|"endpoints públicos"| CENTRAL
    HDRIVE -.->|"réplica P2P"| OTRAS["Otras entidades con la llave del drive"]
```

Puntos clave de lectura:

- **Datos de hogares.** Viven cifrados con Fernet dentro de la base. Las herramientas de Atlas solo devuelven atributos físicos y datos agregados, así que nunca llegan al servidor QVAC.
- **Railway** aloja el servicio web (API y interfaz en un solo servicio) y PostgreSQL. No hace inferencia.
- **Inferencia** corre solo en el servidor QVAC de la organización. No se usa ninguna API de IA en la nube. Open-Meteo es una API de datos, no de IA.
- **Visitas de campo.** El nodo central las lee de la red P2P y las envía por lotes a la API con un token de servicio. Las fotos no se envían a la API.

## Una pregunta a Atlas

Ejemplo con una herramienta. Es el flujo diseñado; el asistente todavía no está construido.

```mermaid
sequenceDiagram
    actor A as Analista
    participant R as Interfaz React
    participant P as API FastAPI
    participant Q as Servidor QVAC
    participant D as Base de datos

    A->>R: "¿Qué hago primero en la zona ZI-04?"
    R->>P: POST de la pregunta, con cookie y token CSRF
    P->>Q: Mensajes y definición de herramientas
    Q-->>P: Tool call plan_zona con id_zona
    P->>D: Consulta de plan y agregados de la zona
    D-->>P: Pasos del plan, datos físicos y agregados
    P->>Q: Resultado de la herramienta
    Q-->>P: Respuesta redactada
    P-->>R: Respuesta, herramientas llamadas y datos devueltos
    R-->>A: Texto con las herramientas y los datos para verificar
```

El modelo no calcula nada: pide datos y los redacta. La interfaz muestra las herramientas llamadas y lo que devolvieron para que el analista pueda comprobar la respuesta.

## Qué viaja a dónde

| Origen | Destino | Qué datos | Protección |
|---|---|---|---|
| Navegador (analista, administrador, ciudadano) | API en Railway | Consultas, resultados, capas, agregados públicos | HTTPS/TLS de Railway. Sesión con cookie HttpOnly y token CSRF en las escrituras. |
| Contraseña de usuario | Base de datos | Hash de la contraseña | Argon2 |
| API | PostgreSQL | Datos de hogares y composición vulnerable | Cifrado de columnas con Fernet. La clave va en variables de entorno, no en el repositorio. |
| Administrador | API | Archivos de datos nuevos (hasta 150 MB por carga) | HTTPS/TLS, sesión con rol y CSRF |
| API | Servidor QVAC | Mensajes del chat y resultados de herramientas: solo atributos físicos de inmuebles, puntajes y agregados. Nunca datos de hogares. | HTTPS/TLS. API key del servidor en variables de entorno. Planeado. |
| API | Open-Meteo | Consulta de pronóstico para Barranquilla | HTTPS. Es una API de datos pública. Planeado. |
| App de campo | Otros técnicos y nodo central | Visitas de campo (registro de visitas) | Almacén local cifrado. Cifrado Noise de Hyperswarm entre pares. Bóveda de llaves con Argon2id. |
| Nodo central | API (`POST /api/campo/visitas`) | Lotes de hasta 200 versiones de visitas. Sin fotos: solo `tiene_foto` y su SHA-256. | HTTPS/TLS. Token de ingesta en la cabecera `X-Campo-Token`. La API compara su SHA-256. |
| API | Nodo central | Capas públicas (zonas, cauces, eventos) | HTTPS/TLS. Solo endpoints públicos, sin inmuebles ni hogares. |
| Nodo central | Otras entidades | Hyperdrive de solo lectura con capas y `metadata.json` | Réplica P2P con cifrado Noise. Solo lectura. |

## Estado

La información de esta sección es la del 10 de diciembre de 2026.

**Existe en `main`**

- API FastAPI con PostgreSQL y PostGIS: autenticación con roles, sesión con cookie HttpOnly y CSRF, endpoints de inmuebles, zonas, capas, plan, resultados, agregados públicos, carga de datos, parámetros, seguimiento y bitácora.
- Cifrado Fernet de los datos de hogares y hash Argon2 de las contraseñas.
- Pipeline de limpieza en `pipeline/` y carga a la base con `api.carga`.
- Endpoint de ingesta `POST /api/campo/visitas` con token de servicio.
- Núcleo P2P de la app de campo en `campo/nucleo` (Autobase, bóveda cifrada con Argon2id).
- Interfaz React: solo el inicio de sesión.

**En pull requests abiertos**

- #75: despliegue en Railway (Dockerfile, `railway.json`, `/api/salud`, interfaz servida por FastAPI).
- #73: nodo central de campo (`campo/central`): indexador, invitaciones, ingesta a la API y unidad Hyperdrive. No se ha probado en Railway; Hyperswarm necesita UDP saliente.
- #74: app de campo de escritorio con Electron y `pear-runtime`.

**Planeado, todavía no existe**

- F1, modelo de riesgo: hoy el gancho `api/recalculo.py` no hace nada. Tras una ingesta de visitas los resultados quedan marcados como desactualizados, pero aún no se recalculan.
- F2, plan de prevención por zona.
- F4, vistas de la interfaz: mapa, panel del analista, vista del administrador y vista ciudadana.
- F6, Atlas y la integración con QVAC. Las seis herramientas (`ranking_zonas`, `plan_zona`, `explicar_inmueble`, `meta_reduccion`, `costeo`, `alertas_lluvia`) son el diseño; ninguna está implementada. El modelo `qwen4-mtp` y las tool calls se probaron el 9 de diciembre de 2026 con una sola herramienta (`plan_zona`), fuera de la aplicación.
- F7, alertas de lluvia con el pronóstico de Open-Meteo.
- Ficha para la familia y mensajes de alerta redactados con QVAC.

Fuentes de diseño: `idea.md` sección 9 y `docs/srs/`. Las referencias externas están en `docs/referencias.md`.
