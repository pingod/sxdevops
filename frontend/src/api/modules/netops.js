import request from '../request'

export const getNetopsStatus = () => request.get('/netops/status/')