from pathlib import Path
from flask import Flask
from flask_cors import CORS
from config import Config
from extensions import db


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)
    db.init_app(app)

    Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
    Path(app.config['REPORT_FOLDER']).mkdir(parents=True, exist_ok=True)
    Path(app.config.get('MUSIC_UPLOAD_FOLDER', 'music_uploads')).mkdir(parents=True, exist_ok=True)

    # RBAC 版本新增了项目、被试、操作日志和数据归属字段。
    # 旧数据库已经存在时，db.create_all() 不会自动补字段，因此启动时做一次轻量兼容迁移。
    with app.app_context():
        from services.rbac_migration_service import ensure_rbac_schema
        ensure_rbac_schema(app)

    from blueprints.auth import bp as auth_bp
    from blueprints.users import bp as users_bp
    from blueprints.devices import bp as devices_bp
    from blueprints.eeg_data import bp as eeg_data_bp
    from blueprints.quality import bp as quality_bp
    from blueprints.features import bp as features_bp
    from blueprints.emotion import bp as emotion_bp
    from blueprints.music_library import bp as music_library_bp
    from blueprints.music_recommend import bp as music_recommend_bp
    from blueprints.music_discovery import bp as music_discovery_bp
    from blueprints.rag_agent import bp as rag_agent_bp
    from blueprints.reports import bp as reports_bp
    from blueprints.dashboard import bp as dashboard_bp
    from blueprints.rbac import bp as rbac_bp
    from blueprints.research import bp as research_bp
    from blueprints.interventions import bp as interventions_bp
    from blueprints.audit import bp as audit_bp
    from blueprints.participation import bp as participation_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(devices_bp)
    app.register_blueprint(eeg_data_bp)
    app.register_blueprint(quality_bp)
    app.register_blueprint(features_bp)
    app.register_blueprint(emotion_bp)
    app.register_blueprint(music_library_bp)
    app.register_blueprint(music_recommend_bp)
    app.register_blueprint(music_discovery_bp)
    app.register_blueprint(rag_agent_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(rbac_bp)
    app.register_blueprint(research_bp)
    app.register_blueprint(interventions_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(participation_bp)

    from services.audit_service import write_operation_log

    @app.after_request
    def audit_after_request(response):
        write_operation_log(response=response)
        return response

    @app.get('/api/health')
    def health():
        return {'code': 0, 'message': 'EEG emotion music platform backend is running'}

    return app


if __name__ == '__main__':
    app = create_app()
    print(app.url_map)
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=False,
        use_reloader=False
    )
