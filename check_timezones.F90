! Use HEMCO's actual option reader, field lookup and local clock. No external data.
program check_timezones
  use HCO_Error_Mod, only: hp, sp, HCO_SUCCESS
  use HCO_State_Mod, only: HCO_State
  use HCO_ExtList_Mod, only: AddExt, AddExtOpt, CoreNr
  use HCO_Clock_Mod, only: HcoClock_InitTzPtr, HcoClock_GetLocal
  implicit none
  logical :: failed

  failed = .false.
  call check('default',   1.0_sp,  1)
  call check('hours',     5.5_sp,  5)
  call check('minutes',  60.0_sp,  1)
  call check('MINUTES', 330.0_sp,  5)
  call check('minutes',-210.0_sp, -4)
  call check('minutes',-720.0_sp,-12)
  call check('minutes', 780.0_sp, 13)
  call check('minutes', 840.0_sp, -1)
  call check('minutes',   0.0_sp,  0)
  call check('minutes',  60.0_sp, -1, no_map=.true.)
  if (failed) error stop 'local clock mismatch'
  print *, 'All ten local clock cases passed'

contains
  subroutine check(units, raw, expected, no_map)
    character(*), intent(in) :: units
    real(sp), intent(in) :: raw
    integer, intent(in) :: expected
    logical, optional, intent(in) :: no_map
    type(HCO_State), pointer :: state
    real(hp) :: hour
    integer :: rc, i

    allocate(state)
    allocate(state%Config, state%Grid, state%Clock)
    allocate(state%Clock%TIMEZONES, state%Grid%XMID, state%Clock%ThisLocHour(26))
    allocate(state%Grid%XMID%Val(1,1))
    state%amIRoot = .false.
    state%Grid%XMID%Val(1,1) = -3.7_hp
    state%Clock%ntz = 26
    ! Supply a unique lookup value for every zone, including midnight wrap.
    state%Clock%ThisLocHour = [(real(i-13,sp), i=1,26)]
    nullify(state%EmisList, state%Clock%TIMEZONES%Val)
    rc = HCO_SUCCESS
    call AddExt(state%Config, 'CORE', CoreNr, .true., 'all', rc)
    if (rc /= HCO_SUCCESS) error stop 'could not register core'
    if (units /= 'default') then
       call AddExtOpt(state%Config, 'Time zone units: '//units, CoreNr, rc)
       if (rc /= HCO_SUCCESS) error stop 'could not register setting'
    endif
    if (.not. present(no_map)) then
       allocate(state%EmisList)
       nullify(state%EmisList%NextCont)
       allocate(state%EmisList%Dct)
       state%EmisList%Dct%cName = 'TIMEZONES'
       allocate(state%EmisList%Dct%Dta)
       associate(d => state%EmisList%Dct%Dta)
         d%SpaceDim = 2
         d%nt = 1
         allocate(d%V2(1))
         allocate(d%V2(1)%Val(1,1))
         d%V2(1)%Val(1,1) = raw
       end associate
    endif
    call HcoClock_InitTzPtr(state, rc)
    if (rc /= HCO_SUCCESS) error stop 'could not bind time zones'
    call HcoClock_GetLocal(state, 1, 1, cH=hour, RC=rc)
    if (rc /= HCO_SUCCESS) error stop 'clock lookup failed'
    print '(a, f9.1, a, f5.1, a, i3)', units, raw, ' -> ', hour, ' expected ', expected
    if (hour /= expected) failed = .true.
    if (.not. present(no_map)) then
       if (state%EmisList%Dct%Dta%V2(1)%Val(1,1) /= raw) error stop 'mutated host data'
    endif
  end subroutine
end program
