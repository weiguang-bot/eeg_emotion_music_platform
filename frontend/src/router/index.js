import Vue from 'vue'
import Router from 'vue-router'

Vue.use(Router)

const Login = () => import('@/components/auth/Login.vue')
const HomeWelcom = () => import('@/components/home/HomeWelcom.vue')

const EegDataList = () => import('@/components/data/EegDataList.vue')
const EegDataUpload = () => import('@/components/data/EegDataUpload.vue')
const EegQuality = () => import('@/components/data/EegQuality.vue')
const BatchQuality = () => import('@/components/data/BatchQuality.vue')
const EmotionInfer = () => import('@/components/emotion/EmotionInfer.vue')
const BatchEmotion = () => import('@/components/emotion/BatchEmotion.vue')

const MusicUpload = () => import('@/components/music/MusicUpload.vue')
const MusicRecommend = () => import('@/components/music/MusicRecommend.vue')
const MusicDiscovery = () => import('@/components/music/MusicDiscovery.vue')
const MusicLibraryManage = () => import('@/components/admin/MusicLibraryManage.vue')

const ReportCenter = () => import('@/components/report/ReportCenter.vue')
const MySubjectProfile = () => import('@/components/user/MySubjectProfile.vue')
const ResearchReports = () => import('@/components/research/ResearchReports.vue')
const InterventionRecords = () => import('@/components/intervention/InterventionRecords.vue')
const ProjectManage = () => import('@/components/research/ProjectManage.vue')
const SubjectManage = () => import('@/components/research/SubjectManage.vue')
const AgentCenter = () => import('@/components/agent/AgentCenter.vue')
const UserProjectCenter = () => import('@/components/participation/UserProjectCenter.vue')
const ResearchParticipationManage = () => import('@/components/participation/ResearchParticipationManage.vue')

const UserManage = () => import('@/components/admin/UserManage.vue')
const RoleManage = () => import('@/components/admin/RoleManage.vue')
const MenuManage = () => import('@/components/admin/MenuManage.vue')
const OperationLog = () => import('@/components/admin/OperationLog.vue')

const ALL_ROLES = ['user', 'researcher', 'admin']
const USER_RESEARCH_ROLES = ['user', 'researcher']
const RESEARCH_ROLES = ['researcher']
const RESEARCH_ADMIN_ROLES = ['researcher', 'admin']
const ADMIN_ROLES = ['admin']

function getStoredUser () {
  const text = localStorage.getItem('user') || sessionStorage.getItem('user') || '{}'
  try { return JSON.parse(text) } catch (e) { return {} }
}

function getStoredRole () {
  const user = getStoredUser()
  return user.role || 'user'
}

function hasRole (to) {
  const roles = to.meta && to.meta.roles
  if (!roles || roles.length === 0) return true
  return roles.includes(getStoredRole())
}

const router = new Router({
  routes: [
    { path: '/', redirect: '/home' },
    { path: '/login', component: Login, meta: { public: true } },
    { path: '/home', component: HomeWelcom, meta: { roles: ALL_ROLES } },

    // 普通用户/科研人员个人业务；管理员不默认进入这些个人业务闭环。
    { path: '/data/upload', component: EegDataUpload, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/data/my', component: EegDataList, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/data/visual', component: EegDataUpload, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/data/quality', component: EegQuality, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/emotion/infer', component: EmotionInfer, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/music/recommend', component: MusicRecommend, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/music/discovery', component: MusicDiscovery, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/report/my', component: ReportCenter, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/subject/self', component: MySubjectProfile, meta: { roles: USER_RESEARCH_ROLES } },
    { path: '/participation/my-projects', component: UserProjectCenter, meta: { roles: ['user'] } },

    // 数据列表是三类角色都有，但查询范围由后端按角色隔离。
    { path: '/data/list', component: EegDataList, meta: { roles: ALL_ROLES } },

    // 科研人员专属批处理与音乐上传。
    { path: '/data/batch-quality', component: BatchQuality, meta: { roles: RESEARCH_ROLES } },
    { path: '/emotion/batch', component: BatchEmotion, meta: { roles: RESEARCH_ROLES } },
    { path: '/music/upload', component: MusicUpload, meta: { roles: RESEARCH_ROLES } },

    // 科研人员 + 管理员共享科研管理入口。
    { path: '/interventions', component: InterventionRecords, meta: { roles: ALL_ROLES } },
    { path: '/research/reports', component: ResearchReports, meta: { roles: RESEARCH_ADMIN_ROLES } },
    { path: '/research/projects', component: ProjectManage, meta: { roles: RESEARCH_ADMIN_ROLES } },
    { path: '/research/subjects', component: SubjectManage, meta: { roles: RESEARCH_ADMIN_ROLES } },
    { path: '/participation/research-manage', component: ResearchParticipationManage, meta: { roles: RESEARCH_ADMIN_ROLES } },

    // 原有智能助手功能保留，但不放进本次角色矩阵菜单。
    { path: '/agent/index', component: AgentCenter, meta: { roles: USER_RESEARCH_ROLES } },

    // 管理员系统治理入口。
    { path: '/admin/music', component: MusicLibraryManage, meta: { roles: ADMIN_ROLES } },
    { path: '/admin/users', component: UserManage, meta: { roles: ADMIN_ROLES } },
    { path: '/admin/roles', component: RoleManage, meta: { roles: ADMIN_ROLES } },
    { path: '/admin/menus', component: MenuManage, meta: { roles: ADMIN_ROLES } },
    { path: '/admin/logs', component: OperationLog, meta: { roles: ADMIN_ROLES } },

    // 兼容旧入口，避免你原来页面跳转失效。
    { path: '/report/index', redirect: '/report/my' }
  ]
})

router.beforeEach((to, from, next) => {
  if (to.meta && to.meta.public) {
    next()
    return
  }

  const token = localStorage.getItem('token') || sessionStorage.getItem('token')
  const isLogin = localStorage.getItem('isLogin') === 'true' || sessionStorage.getItem('isLogin') === 'true'

  if (!token && !isLogin) {
    next('/login')
    return
  }

  if (!hasRole(to)) {
    next('/home')
    return
  }

  next()
})

export default router
