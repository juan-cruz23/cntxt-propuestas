import json
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from propuestas.models import Propuesta, ServicioCatalogo, SolicitudPropuestaIA
from propuestas.services.ai_engine import sincronizar_propuesta_desde_json


@override_settings(
    STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
)
class AIProposalEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('admin_test', 'admin@cntxt.co', 'pass1234')
        self.client = Client()
        self.client.force_login(self.user)

    def test_cargar_catalogo_cntxt_idempotente(self):
        call_command('cargar_catalogo_cntxt')
        count1 = ServicioCatalogo.objects.count()
        self.assertEqual(count1, 140)
        call_command('cargar_catalogo_cntxt')
        self.assertEqual(ServicioCatalogo.objects.count(), 140)

    def test_sincronizar_propuesta_desde_json_crea_3_niveles(self):
        sol = SolicitudPropuestaIA.objects.create(
            creado_por='admin_test',
            cliente_nombre='Carlos Pérez',
            empresa_cliente='Promotora Oriente S.A.S',
            nombre_proyecto_referencia='Reserva El Retiro',
            ubicacion='El Retiro, Antioquia',
        )
        sample_json = {
            'brief': {
                'title': 'Reserva El Retiro',
                'subtitle': 'El Retiro, Antioquia',
                'project_category': 'Parcelaciones y Condominios',
                'estimated_area': 45000,
                'operative_line': 'DISENO',
                'scope_phase': 'FASE_1',
                'status': 'PRECONTRACTUAL',
                'description': 'Parcelación campestre de 25 lotes con enfoque wellness.',
                'completitud_pct': 75,
                'campos_faltantes': [
                    {'campo': 'condicionamiento_temporal', 'criticidad': 'media', 'pregunta_para_red': '¿Fecha objetivo de lanzamiento?'}
                ],
            },
            'diagnostico': {
                'tipo_proyecto': 'Parcelación Campestre Wellness',
                'modelo_negocio': 'MADE',
                'segmento': 'B2B',
                'perfil_cliente': 'ICP Corporativo - Promotora Inmobiliaria',
                'dolores': ['Evitar comoditización', 'Acelerar preventas sobre planos'],
                'deseos': ['Diferenciación absoluta', 'Mayor precio por m²'],
                'retos_principales': ['Topografía inclinada'],
                'conceptos_maestros': ['Well Being', 'Context', 'Storytelling'],
            },
            'propuesta': {
                'nombre_proyecto': 'Reserva El Retiro',
                'nombre_proyecto_subtitulo': 'El Retiro, Antioquia',
                'dirigido_a': 'Carlos Pérez',
                'empresa_cliente': 'Promotora Oriente S.A.S',
                'objetivo_texto': '<p>Transformar el predio en un referente de <strong>Slow Life</strong>.</p>',
                'objetivos_alineados': [
                    {'titulo': 'Diferenciación', 'descripcion': 'Romper el molde tradicional.', 'icono': 'star'},
                    {'titulo': 'ROI Premium', 'descripcion': 'Justificar mayor valor por m².', 'icono': 'target'},
                    {'titulo': 'Preventas Rápidas', 'descripcion': 'Enamorar sobre planos.', 'icono': 'sparkles'},
                ],
                'niveles_acceso': [
                    {
                        'orden': 1,
                        'nombre': 'Acceso Integral Full',
                        'que_es': '<p>Diseño completo + visualización + web.</p>',
                        'para_que': '<p>Máxima velocidad de absorción.</p>',
                        'bloques_que_incluye': [{'numero': '01', 'titulo': 'Urbanismo', 'items': ['Cabida', 'Modelo 3D']}],
                        'dias_entrega': 60,
                        'precio_regular': 45000000,
                        'moneda': 'COP',
                        'aplica_iva': True,
                    },
                    {
                        'orden': 2,
                        'nombre': 'Acceso Estratégico',
                        'es_destacado': True,
                        'que_es': '<p>Diseño Fase 1-2 + visualización comercial.</p>',
                        'para_que': '<p>Lanzamiento comercial sólido.</p>',
                        'bloques_que_incluye': [{'numero': '01', 'titulo': 'Conceptualización', 'items': ['Masterplan']}],
                        'dias_entrega': 40,
                        'precio_regular': 28000000,
                        'moneda': 'COP',
                        'aplica_iva': True,
                    },
                    {
                        'orden': 3,
                        'nombre': 'Acceso Esencial',
                        'que_es': '<p>Prefactibilidad y conceptualización inicial.</p>',
                        'para_que': '<p>Validar business case.</p>',
                        'bloques_que_incluye': [{'numero': '01', 'titulo': 'Diagnóstico', 'items': ['Estudio de cabida']}],
                        'dias_entrega': 20,
                        'precio_regular': 14000000,
                        'moneda': 'COP',
                        'aplica_iva': True,
                    },
                ],
                'requisitos_previos': ['Levantamiento topográfico', 'Certificado de tradición'],
                'consideraciones_texto': '<ul><li>No incluye licencias.</li></ul>',
                'formas_pago': [
                    {'concepto': 'Anticipo', 'porcentaje': 50, 'fecha_pago': 'A la firma'},
                    {'concepto': 'Entrega 1', 'porcentaje': 25, 'fecha_pago': 'Avance 50%'},
                    {'concepto': 'Entrega Final', 'porcentaje': 25, 'fecha_pago': 'A la entrega'},
                ],
            },
            'notas_ajuste_manual': ['Validar multiplicador por 25 lotes.'],
        }

        prop = sincronizar_propuesta_desde_json(sol, sample_json)
        self.assertIsInstance(prop, Propuesta)
        self.assertEqual(prop.estado, 'borrador')
        self.assertEqual(prop.objetivos.count(), 3)
        paquetes = list(prop.paquetes_casa_diseno)
        self.assertEqual(len(paquetes), 3)
        # Verificar orden de más a menos
        self.assertGreater(paquetes[0].precio_regular, paquetes[1].precio_regular)
        self.assertGreater(paquetes[1].precio_regular, paquetes[2].precio_regular)
        self.assertEqual(sum(fp.porcentaje for fp in prop.formas_pago.all()), 100)

        # Smoke test de vistas IA
        self.assertEqual(self.client.get(reverse('propuestas:admin_nueva_ia')).status_code, 200)
        self.assertEqual(self.client.get(reverse('propuestas:admin_catalogo')).status_code, 200)
        self.assertEqual(self.client.get(reverse('propuestas:admin_ia_detalle', args=[sol.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('propuestas:admin_ia_print', args=[sol.pk])).status_code, 200)
        excel_resp = self.client.get(reverse('propuestas:admin_ia_excel', args=[sol.pk]))
        self.assertEqual(excel_resp.status_code, 200)
        self.assertIn('spreadsheetml.sheet', excel_resp['Content-Type'])
        self.assertGreater(len(excel_resp.content), 2000)

    @override_settings(DEBUG=True)
    def test_slack_url_verification_challenge(self):
        from unittest.mock import patch
        with patch.dict('os.environ', {'SLACK_SIGNING_SECRET': ''}):
            resp = self.client.post(
                reverse('propuestas:slack_events'),
                data=json.dumps({'type': 'url_verification', 'challenge': 'abc123'}),
                content_type='application/json',
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'challenge': 'abc123'})

    @override_settings(DEBUG=True)
    def test_slack_slash_command_properto(self):
        from unittest.mock import patch
        with patch.dict('os.environ', {'SLACK_SIGNING_SECRET': ''}):
            resp = self.client.post(
                reverse('propuestas:slack_command'),
                data={'command': '/properto', 'text': 'Casa El Retiro', 'user_name': 'simon'},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['response_type'], 'ephemeral')
        self.assertIn('/admin-panel/nueva-ia/?proyecto=Casa+El+Retiro', body['text'])

    @override_settings(DEBUG=False)
    def test_slack_webhooks_rechazan_sin_secret_o_firma_invalida_en_produccion(self):
        import hashlib
        import hmac
        import time
        from unittest.mock import patch

        # 1. En producción (DEBUG=False), si falta SLACK_SIGNING_SECRET debe rechazar con 403
        with patch.dict('os.environ', {'SLACK_SIGNING_SECRET': ''}):
            for url_name in ('propuestas:slack_events', 'propuestas:slack_interactions', 'propuestas:slack_command'):
                resp = self.client.post(reverse(url_name), data={})
                self.assertEqual(resp.status_code, 403)

        # 2. Con SLACK_SIGNING_SECRET configurado, firma inválida -> 403; firma válida -> 200
        secret = 'test_slack_secret_123'
        payload = json.dumps({'type': 'url_verification', 'challenge': 'ok_firmado'})
        ts = str(int(time.time()))
        sig = 'v0=' + hmac.new(
            secret.encode('utf-8'),
            f'v0:{ts}:{payload}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()

        with patch.dict('os.environ', {'SLACK_SIGNING_SECRET': secret}):
            bad_resp = self.client.post(
                reverse('propuestas:slack_events'),
                data=payload,
                content_type='application/json',
                HTTP_X_SLACK_REQUEST_TIMESTAMP=ts,
                HTTP_X_SLACK_SIGNATURE='v0=firma_falsa',
            )
            self.assertEqual(bad_resp.status_code, 403)

            ok_resp = self.client.post(
                reverse('propuestas:slack_events'),
                data=payload,
                content_type='application/json',
                HTTP_X_SLACK_REQUEST_TIMESTAMP=ts,
                HTTP_X_SLACK_SIGNATURE=sig,
            )
            self.assertEqual(ok_resp.status_code, 200)
            self.assertEqual(ok_resp.json(), {'challenge': 'ok_firmado'})

    def test_tema_dark_y_light_en_propuesta_publica_y_print(self):
        from datetime import date
        prop = Propuesta.objects.create(
            nombre_proyecto='Casa Luz',
            dirigido_a='Ana Gómez',
            fecha_presentacion=date.today(),
            objetivo_texto='<p>Objetivo prueba</p>',
            estado='publicada',
            tema_visual='light',
            incluye_casa_diseno=True,
        )
        # Respeta el tema guardado en la propuesta (light)
        resp_light = self.client.get(reverse('propuestas:propuesta_casa_diseno', args=[prop.slug]))
        self.assertEqual(resp_light.status_code, 200)
        self.assertContains(resp_light, 'data-theme="light"')
        self.assertContains(resp_light, 'btnPublicThemeToggle')

        # Permite override temporal por query param (?tema=dark)
        resp_dark = self.client.get(reverse('propuestas:propuesta_casa_diseno', args=[prop.slug]) + '?tema=dark')
        self.assertEqual(resp_dark.status_code, 200)
        self.assertContains(resp_dark, 'data-theme="dark"')

        # Toggle de tema desde el dashboard y vista de impresión directa
        toggle_resp = self.client.post(reverse('propuestas:admin_toggle_tema', args=[prop.pk]))
        self.assertEqual(toggle_resp.status_code, 302)
        prop.refresh_from_db()
        self.assertEqual(prop.tema_visual, 'dark')

        print_resp = self.client.get(reverse('propuestas:admin_propuesta_print', args=[prop.pk]))
        self.assertEqual(print_resp.status_code, 200)
        self.assertContains(print_resp, 'data-theme="dark"')

    def test_dinamica_firmas_cntxt_y_cliente_en_pdf(self):
        from datetime import date
        from propuestas.models import Paquete
        prop = Propuesta.objects.create(
            nombre_proyecto='Torre Norte',
            dirigido_a='Laura Méndez',
            empresa_cliente='Inversiones Norte S.A.S.',
            fecha_presentacion=date.today(),
            objetivo_texto='<p>Objetivo prueba firmas</p>',
            estado='publicada',
            incluye_casa_diseno=True,
        )
        pkg_full = Paquete.objects.create(propuesta=prop, tipo='casa_diseno', nombre='Acceso Integral Full', precio_regular=50000000, moneda='COP', orden=1)
        pkg_est = Paquete.objects.create(propuesta=prop, tipo='casa_diseno', nombre='Acceso Estratégico', precio_regular=30000000, moneda='COP', orden=2)
        pkg_ese = Paquete.objects.create(propuesta=prop, tipo='casa_diseno', nombre='Acceso Esencial', precio_regular=15000000, moneda='COP', orden=3)
        fake_png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='

        # 1. Guardar firma de CNTXT + una firma adicional (co-firmante CNTXT) desde el panel de impresión
        save_resp = self.client.post(
            reverse('propuestas:admin_guardar_firmas', args=[prop.pk]),
            data={
                'firma_cntxt_nombre': 'Simón Restrepo',
                'firma_cntxt_cargo': 'Director · CNTXT',
                'firma_cntxt_imagen': fake_png,
                'firmas_adicionales_json': json.dumps([
                    {
                        'parte': 'cntxt',
                        'nombre': 'Juan Cruz',
                        'cargo': 'Socio Director · CNTXT',
                        'numero_identificacion': '987654321',
                        'empresa': 'CNTXT',
                        'firma_imagen': fake_png,
                    }
                ]),
            },
        )
        self.assertEqual(save_resp.status_code, 200)
        self.assertEqual(save_resp.json(), {'ok': True})

        # 2. Cliente acepta seleccionando Acceso Estratégico + datos legales + firma
        accept_resp = self.client.post(
            reverse('propuestas:aceptar_casa_diseno', args=[prop.slug]),
            data={
                'paquete_id': str(pkg_est.pk),
                'nombre': 'Laura Méndez',
                'numero_identificacion': '1037654321',
                'cargo': 'Gerente General',
                'empresa': 'Inversiones Norte S.A.S.',
                'email': 'laura@norte.co',
                'firma_imagen': fake_png,
            },
        )
        self.assertEqual(accept_resp.status_code, 200)
        self.assertTrue(accept_resp.json()['ok'])
        self.assertEqual(accept_resp.json()['paquete_nombre'], 'Acceso Estratégico')

        # 3. Verificar que el PDF muestra PROPUESTA APROBADA, SOLO el paquete elegido y todos los datos legales
        pdf_resp = self.client.get(reverse('propuestas:admin_propuesta_print', args=[prop.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertContains(pdf_resp, 'PROPUESTA APROBADA')
        self.assertContains(pdf_resp, 'Simón Restrepo')
        self.assertContains(pdf_resp, 'Juan Cruz')
        self.assertContains(pdf_resp, 'Laura Méndez')
        self.assertContains(pdf_resp, '1037654321')
        self.assertContains(pdf_resp, 'Gerente General')
        self.assertContains(pdf_resp, 'Inversiones Norte S.A.S.')
        self.assertContains(pdf_resp, 'Sello de aprobación:')
        self.assertContains(pdf_resp, fake_png)
        # Solo muestra el acceso aprobado (no los otros 2 en las tarjetas de alcance)
        self.assertContains(pdf_resp, 'Acceso Estratégico')
        self.assertNotContains(pdf_resp, f'<h3>{pkg_full.nombre}</h3>')
        self.assertNotContains(pdf_resp, f'<h3>{pkg_ese.nombre}</h3>')

        # 4. Agregar un co-firmante desde la vista pública y confirmar que aparece en la página pública
        co_resp = self.client.post(
            reverse('propuestas:cofirmar_casa_diseno', args=[prop.slug]),
            data={
                'parte': 'cliente',
                'nombre': 'Norma Montoya',
                'numero_identificacion': '43210987',
                'cargo': 'Co-propietaria',
                'empresa': 'Inversiones Norte S.A.S.',
                'firma_imagen': fake_png,
            },
        )
        self.assertEqual(co_resp.status_code, 200)
        self.assertTrue(co_resp.json()['ok'])

        pub_resp = self.client.get(reverse('propuestas:propuesta_casa_diseno', args=[prop.slug]))
        self.assertEqual(pub_resp.status_code, 200)
        self.assertContains(pub_resp, 'Norma Montoya')
        self.assertContains(pub_resp, 'Simón Restrepo')
        self.assertContains(pub_resp, 'btnAbrirCofirmar')
